#  Hawkgram - Telegram MTProto API Client Library for Python
#  Copyright (C) 2026-present Lone Hawk <https://github.com/Lone-Hawk>
#
#  This file is part of Hawkgram.
#
#  Hawkgram is free software: you can redistribute it and/or modify
#  it under the terms of the GNU Lesser General Public License as published
#  by the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  Hawkgram is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU Lesser General Public License for more details.
#
#  You should have received a copy of the GNU Lesser General Public License
#  along with Hawkgram.  If not, see <http://www.gnu.org/licenses/>.

"""Uploads and downloads: file I/O in threads and progress reporting"""

"""Uploads and downloads over several connections: pool sizes, flood waits, the rate limiter, parallel downloads"""

import asyncio
import io
import os
from contextlib import aclosing
from types import SimpleNamespace

import pytest
import pytest_asyncio

import pyrogram
from pyrogram import raw
from pyrogram.errors import FilePartInvalid, FloodPremiumWait, FloodWait
from pyrogram.file_id import FileId, FileType
from pyrogram.transfers import AdaptiveRateLimiter, ReadAheadBudget

T = raw.types

PART_SIZE = 512 * 1024
CHUNK_SIZE = 1024 * 1024

BOT = SimpleNamespace(is_bot=True, is_premium=False)
USER = SimpleNamespace(is_bot=False, is_premium=False)
PREMIUM = SimpleNamespace(is_bot=False, is_premium=True)


class Server:
    """The DC behind every connection: keeps uploaded parts, serves file chunks and fails requests on demand.

    Requests are keyed by part number (uploads) or chunk number (downloads). *answers* maps a key to a list of what
    to do with its next requests: an exception to raise, an int to return that many bytes fewer, or a coroutine
    function to await before answering.
    """

    def __init__(self, data=b"", delay=None, answers=None):
        self.data = data
        self.delay = delay or (lambda key: 0)
        self.answers = answers or {}
        self.parts = {}
        self.requests = []
        self.sessions = {}
        self.cancelled = 0

    def session(self, connection):
        if connection not in self.sessions:
            self.sessions[connection] = Connection(self, connection)

        return self.sessions[connection]

    async def answer(self, query, kwargs):
        # Flood waits must come back to the transfer, which waits them out, not be slept on by the session
        assert kwargs.get("sleep_threshold") == 0

        if isinstance(query, raw.functions.upload.GetFile):
            key = query.offset // CHUNK_SIZE
        else:
            key = query.file_part

        self.requests.append(key)
        await asyncio.sleep(self.delay(key))

        todo = self.answers.get(key)
        shorter = 0

        if todo:
            action = todo.pop(0)

            if isinstance(action, BaseException):
                raise action
            elif isinstance(action, int):
                shorter = action  # Negative: that many bytes more
            else:
                await action()

        if isinstance(query, raw.functions.upload.GetFile):
            data = self.data[query.offset:query.offset + query.limit]
            data = data[:len(data) - shorter] if shorter >= 0 else data + b"x" * -shorter
            return T.upload.File(type=T.storage.FileUnknown(), mtime=0, bytes=data)

        self.parts.setdefault(query.file_part, []).append(query.bytes)
        return True

    def uploaded(self):
        assert all(len(copies) == 1 or len(set(copies)) == 1 for copies in self.parts.values())
        return b"".join(self.parts[i][0] for i in sorted(self.parts))


class Connection:
    """One media session: remembers the most requests it carried at once"""

    def __init__(self, server, connection):
        self.server = server
        self.connection = connection
        self.in_flight = 0
        self.most_in_flight = 0

    async def invoke(self, query, *args, **kwargs):
        self.in_flight += 1
        self.most_in_flight = max(self.most_in_flight, self.in_flight)

        try:
            return await self.server.answer(query, kwargs)
        except asyncio.CancelledError:
            self.server.cancelled += 1
            raise
        finally:
            self.in_flight -= 1


@pytest_asyncio.fixture
async def client(tmp_path):
    client = pyrogram.Client("parallel", api_id=1, api_hash="0" * 32, in_memory=True, workdir=str(tmp_path))
    await client.storage.open()
    await client.storage.dc_id(2)
    client.me = USER

    return client


def serve(client, server):
    async def get_media_session(dc_id, is_cdn=False, connection=0):
        return server.session(connection)

    client._get_media_session = get_media_session
    return server


class FakeTime:
    def __init__(self):
        self.now = 1000.0
        self.slept = []

    def clock(self):
        return self.now

    async def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds
        await asyncio.sleep(0)


@pytest.fixture
def fake_time(monkeypatch):
    fake = FakeTime()
    monkeypatch.setattr(AdaptiveRateLimiter, "clock", staticmethod(fake.clock))
    monkeypatch.setattr(AdaptiveRateLimiter, "sleep", staticmethod(fake.sleep))

    return fake


def document_file_id():
    return FileId(file_type=FileType.DOCUMENT, dc_id=2, media_id=1, access_hash=2)


# ---------------------------------------------------------------------------------------------------------------
# Uploads: connections by account type, two parts at a time on each
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("me, upload_connections, expected", [
    (BOT, None, 8), (USER, None, 12), (PREMIUM, None, 14), (BOT, 3, 3)
], ids=["bot", "user", "premium", "set"])
async def test_big_upload_connections_depend_on_the_account(client, me, upload_connections, expected):
    client.me = me
    client.upload_connections = upload_connections
    # Parts are read in a thread first: answered at once, the two parts of a connection might never overlap
    server = serve(client, Server(delay=lambda part: 0.02))
    data = os.urandom(30 * PART_SIZE + 5)  # 31 parts, more than 14 connections x 2 can take at once

    uploaded = await client.save_file(io.BytesIO(data))

    assert isinstance(uploaded, T.InputFileBig) and uploaded.parts == 31
    assert server.uploaded() == data and sorted(server.requests) == list(range(31))
    assert sorted(server.sessions) == list(range(expected))
    assert max(s.most_in_flight for s in server.sessions.values()) == 2


@pytest.mark.asyncio
async def test_small_upload_goes_over_one_connection_in_order(client):
    server = serve(client, Server())
    data = os.urandom(5 * PART_SIZE)

    uploaded = await client.save_file(io.BytesIO(data))

    assert isinstance(uploaded, T.InputFile) and server.requests == list(range(5))
    assert list(server.sessions) == [0] and server.sessions[0].most_in_flight == 1
    assert server.uploaded() == data


@pytest.mark.asyncio
async def test_failed_part_cancels_the_parts_in_flight(client):
    never = asyncio.Event()
    slow = {part: [never.wait] for part in range(31) if part != 3}
    server = serve(client, Server(answers={3: [FilePartInvalid()], **slow}))

    # The other parts used to be waited for; here they would never finish
    with pytest.raises(FilePartInvalid):
        await asyncio.wait_for(client.save_file(io.BytesIO(os.urandom(30 * PART_SIZE + 5))), 5)

    assert server.cancelled > 0
    assert all(s.in_flight == 0 for s in server.sessions.values())


@pytest.mark.asyncio
async def test_file_shrinking_during_the_upload_fails_it(client, tmp_path, monkeypatch):
    serve(client, Server())
    real_read = pyrogram.file_io.PartFile.read_sync

    def read_sync(self, offset, size):
        return real_read(self, offset, size)[:-1] if offset == 4 * PART_SIZE else real_read(self, offset, size)

    monkeypatch.setattr(pyrogram.file_io.PartFile, "read_sync", read_sync)

    with pytest.raises(ValueError, match="changed"):
        await client.save_file(io.BytesIO(os.urandom(30 * PART_SIZE)))


# ---------------------------------------------------------------------------------------------------------------
# Flood waits of parts are waited out
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("error", [FloodWait, FloodPremiumWait])
async def test_flood_wait_on_a_part_is_waited_out(client, fake_time, error):
    # Longer than the 10 s sleep_threshold, which used to fail the whole upload
    server = serve(client, Server(answers={5: [error(value=60)]}))
    data = os.urandom(30 * PART_SIZE + 5)

    assert (await client.save_file(io.BytesIO(data))).parts == 31

    assert server.uploaded() == data and server.requests.count(5) == 2
    assert sum(fake_time.slept) >= 60


@pytest.mark.asyncio
async def test_flood_wait_on_a_chunk_is_waited_out(client, fake_time):
    data = os.urandom(4 * CHUNK_SIZE + 3)
    server = serve(client, Server(data, answers={2: [FloodWait(value=45)]}))

    chunks = [chunk async for chunk in client.get_file(document_file_id(), len(data))]

    assert b"".join(chunks) == data and server.requests.count(2) == 2
    assert sum(fake_time.slept) >= 45


@pytest.mark.asyncio
async def test_flood_wait_over_five_minutes_fails_the_upload(client, fake_time):
    serve(client, Server(answers={0: [FloodWait(value=301)]}))

    with pytest.raises(FloodWait):
        await client.save_file(io.BytesIO(os.urandom(3 * PART_SIZE)))

    assert fake_time.slept == []


@pytest.mark.asyncio
async def test_part_is_retried_16_times(client, fake_time):
    server = serve(client, Server(answers={0: [FloodWait(value=1) for _ in range(17)]}))

    with pytest.raises(FloodWait):
        await client.save_file(io.BytesIO(os.urandom(3 * PART_SIZE)))

    assert server.requests == [0] * 17


@pytest.mark.asyncio
async def test_part_waits_out_16_flood_waits(client, fake_time):
    server = serve(client, Server(answers={0: [FloodWait(value=1) for _ in range(16)]}))

    assert (await client.save_file(io.BytesIO(os.urandom(3 * PART_SIZE)))).parts == 3

    assert server.requests == [0] * 17 + [1, 2]


@pytest.mark.asyncio
async def test_upload_stalled_for_15_minutes_is_ended(client, fake_time):
    server = serve(client, Server(answers={0: [FloodWait(value=290) for _ in range(10)]}))

    # Three waits take 870 s; a fourth would leave nothing transferred for over 900 s
    with pytest.raises(TimeoutError, match="stalled"):
        await client.save_file(io.BytesIO(os.urandom(3 * PART_SIZE)))

    assert server.requests == [0] * 4


@pytest.mark.asyncio
async def test_parts_that_go_through_keep_a_transfer_alive(client, fake_time):
    # 31 parts, each waiting 200 s: an hour and a half in all, but never 15 minutes without progress
    server = serve(client, Server(answers={part: [FloodWait(value=200)] for part in range(31)}))
    client.upload_connections = 1

    assert (await client.save_file(io.BytesIO(os.urandom(30 * PART_SIZE + 5)))).parts == 31
    assert len(server.requests) == 62


# ---------------------------------------------------------------------------------------------------------------
# AdaptiveRateLimiter
# ---------------------------------------------------------------------------------------------------------------

async def acquire_times(limiter, fake_time, count):
    times = []

    for _ in range(count):
        await limiter.acquire()
        times.append(round(fake_time.now - 1000, 3))

    return times


@pytest.mark.asyncio
async def test_rate_limiter_paces_requests(fake_time):
    limiter = AdaptiveRateLimiter(10)

    assert await acquire_times(limiter, fake_time, 4) == [0, 0.1, 0.2, 0.3]


@pytest.mark.asyncio
async def test_concurrent_requests_get_consecutive_slots(fake_time, monkeypatch):
    limiter = AdaptiveRateLimiter(10)
    wake_ups = []

    async def sleep(seconds):
        # The clock stands still: every request waits for its own slot from the same moment
        wake_ups.append(round(seconds, 3))
        await asyncio.sleep(0)

    monkeypatch.setattr(AdaptiveRateLimiter, "sleep", staticmethod(sleep))

    await asyncio.gather(*(limiter.acquire() for _ in range(5)))

    assert sorted(wake_ups) == [0.1, 0.2, 0.3, 0.4]


@pytest.mark.asyncio
async def test_flood_wait_pauses_and_slows_down_once_for_the_parts_in_flight(fake_time):
    limiter = AdaptiveRateLimiter(10)

    for _ in range(5):
        limiter.flood(4)

    assert limiter.rate == 5
    assert await acquire_times(limiter, fake_time, 2) == [4, 4.2]

    # A later flood wait slows it down again, not below the minimum
    for _ in range(10):
        fake_time.now += 10
        limiter.flood(1)

    assert limiter.rate == limiter.min_rate == 1


@pytest.mark.asyncio
async def test_rate_limiter_speeds_back_up_on_success(fake_time):
    limiter = AdaptiveRateLimiter(10)
    limiter.flood(1)

    for _ in range(24):
        limiter.success()

    assert 5 < limiter.rate < 10

    for _ in range(10):
        limiter.success()

    assert limiter.rate == 10


@pytest.mark.asyncio
async def test_unlimited_rate_still_waits_out_flood_waits(fake_time):
    limiter = AdaptiveRateLimiter(None)

    assert await acquire_times(limiter, fake_time, 3) == [0, 0, 0]

    limiter.flood(7)

    assert limiter.rate is None
    assert await acquire_times(limiter, fake_time, 2) == [7, 7]


@pytest.mark.parametrize("me, upload, download", [(BOT, 40, 40), (USER, 30, 20), (PREMIUM, None, None)],
                         ids=["bot", "user", "premium"])
def test_transfer_rates_depend_on_the_account(tmp_path, monkeypatch, me, upload, download):
    monkeypatch.undo()  # The rates the library ships with, not the unpaced ones of the tests
    client = pyrogram.Client("rates", api_id=1, api_hash="0" * 32, in_memory=True, workdir=str(tmp_path))
    client.me = me

    assert client._get_transfer_limiter("upload").rate == upload
    assert client._get_transfer_limiter("download").rate == download
    # One per direction, shared by every transfer of the client
    assert client._get_transfer_limiter("upload") is client._get_transfer_limiter("upload")

    client.me = PREMIUM
    assert client._get_transfer_limiter("upload").rate is None


# ---------------------------------------------------------------------------------------------------------------
# ReadAheadBudget
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_read_ahead_budget_serves_waiters_in_order():
    budget = ReadAheadBudget(3)
    order = []

    async def take(name, amount):
        await budget.acquire(amount)
        order.append(name)

    await budget.acquire(3)
    tasks = [asyncio.create_task(take("big", 2)), asyncio.create_task(take("small", 1))]
    await asyncio.sleep(0)

    budget.release(1)
    await asyncio.sleep(0)
    # The small request fits, but waits for the big one before it
    assert order == []

    budget.release(2)
    await asyncio.gather(*tasks)
    assert order == ["big", "small"] and budget.available == 0


@pytest.mark.asyncio
async def test_cancelled_budget_waiter_takes_nothing():
    budget = ReadAheadBudget(2)
    await budget.acquire(2)
    waiter = asyncio.create_task(budget.acquire(2))
    await asyncio.sleep(0)

    waiter.cancel()
    await asyncio.gather(waiter, return_exceptions=True)
    budget.release(2)

    assert budget.available == 2 and not budget.waiters


# ---------------------------------------------------------------------------------------------------------------
# Parallel downloads
# ---------------------------------------------------------------------------------------------------------------

def reversed_delays(chunks):
    """Later chunks answer sooner, so chunks arrive out of order.

    Steps of 20 ms: shorter ones fall within one tick of the Windows timer (about 15.6 ms), and the chunks then
    answer in the order they were asked for.
    """
    return lambda key: (chunks - key) * 0.02


@pytest.mark.asyncio
@pytest.mark.parametrize("me, connections, workers", [(USER, 5, 3), (BOT, 5, 3), (PREMIUM, 6, 4)],
                         ids=["user", "bot", "premium"])
async def test_download_to_disk_goes_over_the_pool(client, tmp_path, me, connections, workers):
    client.me = me
    data = os.urandom(30 * CHUNK_SIZE + 5)
    server = serve(client, Server(data, delay=reversed_delays(31)))

    result = await client.handle_download((document_file_id(), str(tmp_path), "video.mp4", False, len(data), None, ()))

    assert result == str(tmp_path / "video.mp4") and (tmp_path / "video.mp4").read_bytes() == data
    assert sorted(server.requests) == list(range(31))
    assert sorted(server.sessions) == list(range(connections))
    assert max(s.most_in_flight for s in server.sessions.values()) == workers


@pytest.mark.asyncio
async def test_download_to_disk_writes_chunks_in_place_in_a_presized_file(client, tmp_path, monkeypatch):
    data = os.urandom(10 * CHUNK_SIZE + 5)
    serve(client, Server(data, delay=reversed_delays(11)))
    sizes, writes = [], []
    part_file = pyrogram.file_io.PartFile
    real_truncate, real_write = part_file.truncate_sync, part_file.write_sync

    def truncate_sync(self, size):
        sizes.append(size)
        real_truncate(self, size)

    def write_sync(self, offset, chunk):
        writes.append(offset)
        real_write(self, offset, chunk)

    monkeypatch.setattr(part_file, "truncate_sync", truncate_sync)
    monkeypatch.setattr(part_file, "write_sync", write_sync)

    await client.handle_download((document_file_id(), str(tmp_path), "video.mp4", False, len(data), None, ()))

    assert sizes == [len(data)]
    assert sorted(writes) == [i * CHUNK_SIZE for i in range(11)] and writes != sorted(writes)
    assert (tmp_path / "video.mp4").read_bytes() == data


@pytest.mark.asyncio
@pytest.mark.parametrize("answer", [1, -1, FilePartInvalid()], ids=["short", "long", "error"])
async def test_bad_chunk_fails_the_download_and_nothing_is_saved(client, tmp_path, answer):
    data = os.urandom(10 * CHUNK_SIZE + 5)
    # The last chunk too: a file ending early must not pass for a complete one
    server = serve(client, Server(data, answers={4: [answer], 10: [answer]}))
    directory = tmp_path / "downloads"

    result = await client.handle_download(
        (document_file_id(), str(directory), "video.mp4", False, len(data), None, ())
    )

    assert result is None and list(directory.iterdir()) == []
    assert all(s.in_flight == 0 for s in server.sessions.values())


@pytest.mark.asyncio
async def test_short_first_chunk_fails_the_download(client):
    data = os.urandom(3 * CHUNK_SIZE)
    serve(client, Server(data, answers={0: [10]}))

    with pytest.raises(ValueError, match="incomplete"):
        async for _ in client.get_file(document_file_id(), len(data)):
            pass


@pytest.mark.asyncio
async def test_short_chunk_fails_a_stream(client):
    data = os.urandom(10 * CHUNK_SIZE + 5)
    serve(client, Server(data, answers={6: [CHUNK_SIZE // 2]}))
    chunks = []

    with pytest.raises(ValueError, match="incomplete"):
        async for chunk in client.get_file(document_file_id(), len(data)):
            chunks.append(chunk)

    # Everything before the bad chunk was good
    assert b"".join(chunks) == data[:len(chunks) * CHUNK_SIZE] and len(chunks) <= 6


@pytest.mark.asyncio
async def test_in_memory_download_and_streams_get_the_chunks_in_order(client, tmp_path):
    data = os.urandom(20 * CHUNK_SIZE + 5)
    server = serve(client, Server(data, delay=reversed_delays(21)))

    in_memory = await client.handle_download((document_file_id(), str(tmp_path), "a.mp4", True, len(data), None, ()))
    streamed = [chunk async for chunk in client.get_file(document_file_id(), len(data))]

    assert in_memory.getvalue() == data and in_memory.tell() == len(data)
    assert b"".join(streamed) == data and [len(c) for c in streamed] == [CHUNK_SIZE] * 20 + [5]
    assert len(server.sessions) == 5
    assert client.read_ahead_budget.available == client.read_ahead_budget.size


@pytest.mark.asyncio
async def test_stream_of_a_range_goes_parallel(client):
    data = os.urandom(20 * CHUNK_SIZE + 5)
    server = serve(client, Server(data))

    chunks = [chunk async for chunk in client.get_file(document_file_id(), len(data), limit=5, offset=14)]

    assert b"".join(chunks) == data[14 * CHUNK_SIZE:19 * CHUNK_SIZE]
    assert sorted(server.requests) == list(range(14, 19)) and len(server.sessions) == 2


@pytest.mark.asyncio
async def test_read_ahead_budget_bounds_the_chunks_fetched_ahead(client):
    client.read_ahead_budget = ReadAheadBudget(4 * CHUNK_SIZE)
    data = os.urandom(20 * CHUNK_SIZE)
    server = serve(client, Server(data))
    chunks = client.get_file(document_file_id(), len(data))

    first = await chunks.__anext__()
    for _ in range(20):
        await asyncio.sleep(0)

    # The first chunk, and four more fetched while the reader has it
    assert first == data[:CHUNK_SIZE] and len(server.requests) == 5

    rest = [chunk async for chunk in chunks]

    assert first + b"".join(rest) == data
    assert client.read_ahead_budget.available == 4 * CHUNK_SIZE


@pytest.mark.asyncio
async def test_reader_stopping_early_gives_the_budget_back(client):
    data = os.urandom(20 * CHUNK_SIZE)
    server = serve(client, Server(data, delay=lambda key: 0.001))

    async with aclosing(client.get_file(document_file_id(), len(data))) as chunks:
        async for chunk in chunks:
            if chunk == data[CHUNK_SIZE:2 * CHUNK_SIZE]:
                break

    # The requests still running are stopped, and the chunks never read give their budget back
    assert all(s.in_flight == 0 for s in server.sessions.values())
    assert client.read_ahead_budget.available == client.read_ahead_budget.size


@pytest.mark.asyncio
async def test_failed_extra_connection_leaves_the_others_to_download(client, tmp_path):
    data = os.urandom(20 * CHUNK_SIZE + 5)
    server = Server(data)

    async def get_media_session(dc_id, is_cdn=False, connection=0):
        if connection == 2:
            raise OSError("connection refused")
        return server.session(connection)

    client._get_media_session = get_media_session

    result = await client.handle_download((document_file_id(), str(tmp_path), "video.mp4", False, len(data), None, ()))

    assert (tmp_path / "video.mp4").read_bytes() == data and result
    assert sorted(server.sessions) == [0, 1, 3, 4]


@pytest.mark.asyncio
@pytest.mark.parametrize("file_size", [None, 0, 5])
async def test_download_of_unknown_or_small_size_stays_on_one_connection(client, tmp_path, file_size):
    data = os.urandom(3 * CHUNK_SIZE + 5)
    server = serve(client, Server(data))

    chunks = [chunk async for chunk in client.get_file(document_file_id(), file_size)]

    # Read until a short chunk, as before: a size of one chunk or less (even a wrong one) leaves nothing to parallelize
    assert b"".join(chunks) == data
    assert list(server.sessions) == [0] and server.sessions[0].most_in_flight == 1


@pytest.mark.asyncio
async def test_parallel_download_progress(client, tmp_path):
    data = os.urandom(10 * CHUNK_SIZE + 5)
    serve(client, Server(data, delay=reversed_delays(11)))
    calls = []

    async def progress(current, total, *args):
        calls.append((current, total, args))

    packet = (document_file_id(), str(tmp_path), "video.mp4", False, len(data), progress, ("arg",))
    await client.handle_download(packet)

    currents = [c for c, _, _ in calls]
    assert len(calls) == 11 and currents == sorted(currents) and currents[-1] == len(data)
    assert {(t, a) for _, t, a in calls} == {(len(data), ("arg",))}


@pytest.mark.asyncio
async def test_stop_transmission_stops_a_parallel_download(client, tmp_path):
    data = os.urandom(10 * CHUNK_SIZE + 5)
    server = serve(client, Server(data, delay=lambda key: 0.001))

    async def progress(current, total):
        if current >= 3 * CHUNK_SIZE:
            raise pyrogram.StopTransmission()

    packet = (document_file_id(), str(tmp_path), "video.mp4", False, len(data), progress, ())

    assert await client.handle_download(packet) is None
    assert list(tmp_path.iterdir()) == [] and len(server.requests) < 11 + 15


# ---------------------------------------------------------------------------------------------------------------
# The name given to Telegram
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("size", [5, 11 * 1024 * 1024], ids=["small", "big"])
@pytest.mark.parametrize("as_object", [False, True], ids=["path", "file-object"])
async def test_uploads_send_the_file_name_without_its_folder(client, tmp_path, size, as_object):
    serve(client, Server())
    path = tmp_path / "photo.jpg"
    path.write_bytes(bytes(size))

    if as_object:
        with open(path, "rb") as file:
            uploaded = await client.save_file(file)
    else:
        uploaded = await client.save_file(str(path))

    assert uploaded.name == "photo.jpg"


@pytest.mark.asyncio
async def test_a_file_without_a_usable_name_is_uploaded(client, tmp_path):
    serve(client, Server())
    (tmp_path / "x").write_bytes(b"data")

    # The name of a file opened by its descriptor is a number
    with open(os.open(tmp_path / "x", os.O_RDONLY), "rb") as file:
        uploaded = await client.save_file(file)

    assert uploaded.name == "file.jpg"
    uploaded.write()
    assert (await client.save_file(io.BytesIO(b"data"))).name == "file.jpg"
