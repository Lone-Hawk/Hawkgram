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

"""Regression tests for the security audit fixes."""

import asyncio
import os
import random
import stat
import struct
import threading
import time
from hashlib import sha1, sha256
from io import BytesIO
from types import SimpleNamespace

import pytest

import pyrogram
from pyrogram import enums, raw, types, utils
from pyrogram.connection.transport import TCPFull, TCPIntermediate
from pyrogram.crypto import aes, mtproto, prime, rsa
from pyrogram.errors import RPCError, SecurityCheckMismatch, UnknownError, rpc_error
from pyrogram.file_id import FileId, FileType, FileUniqueId, FileUniqueType
from pyrogram.parser.parser import Parser
from pyrogram.raw.core import Bytes, GzipPacked, TLObject
from pyrogram.session.auth import Auth
from pyrogram.session.internals import MsgId
from pyrogram.storage import FileStorage

T = raw.types


def make_client(workdir):
    return pyrogram.Client("security", api_id=1, api_hash="0" * 32, in_memory=True, workdir=str(workdir))


# ---------------------------------------------------------------------------------------------------------------
# Path traversal in downloads
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, expected", [
    ("report.pdf", "report.pdf"),
    ("../../etc/passwd", "passwd"),
    ("..\\..\\..\\home\\alice\\.bashrc", ".bashrc"),
    ("dir/sub\\file.txt", "file.txt"),
    ("..", ""),
    (".", ""),
    ("..\\", ""),
    ("bad\x00name\x1f.txt", "badname.txt"),
    ("", ""),
])
def test_sanitize_file_name(name, expected):
    assert utils.sanitize_file_name(name) == expected


@pytest.mark.parametrize("name, expected", [
    ("report.pdf", "report.pdf"),
    ("a:b.txt", "a_b.txt"),
    ('what?<is>"this"|*.txt', "what__is__this___.txt"),
    ("notes.txt. . ", "notes.txt"),
    ("CON", "_CON"),
    ("nul.zip", "_nul.zip"),
    ("Com1 .log", "_Com1 .log"),
    ("LPT¹", "_LPT¹"),
    ("CONSOLE.txt", "CONSOLE.txt"),
    ("...", ""),
    (". .", ""),
])
def test_sanitize_file_name_on_windows(monkeypatch, name, expected):
    # Names Windows can't create, or maps to devices, used to make the download fail or go to a device
    monkeypatch.setattr(utils, "os", SimpleNamespace(name="nt"))

    assert utils.sanitize_file_name(name) == expected


def test_windows_rules_only_apply_on_windows(monkeypatch):
    monkeypatch.setattr(utils, "os", SimpleNamespace(name="posix"))

    assert utils.sanitize_file_name('CON:"x".txt.') == 'CON:"x".txt.'


@pytest.mark.asyncio
async def test_handle_download_refuses_to_leave_the_directory(tmp_path):
    client = make_client(tmp_path)

    for name in ("../escape.txt", os.path.join("..", "escape.txt"), "sub/../../escape.txt"):
        with pytest.raises(ValueError):
            await client.handle_download((None, str(tmp_path / "downloads"), name, False, 0, None, ()))

    assert not (tmp_path / "escape.txt").exists()


@pytest.mark.asyncio
async def test_download_media_strips_directories_from_sender_file_names(tmp_path):
    client = make_client(tmp_path)
    captured = []

    async def fake_handle_download(packet, replace=True):
        captured.append(packet)

    client.handle_download = fake_handle_download

    file_id = FileId(file_type=FileType.DOCUMENT, dc_id=2, media_id=1, access_hash=2).encode()
    file_unique_id = FileUniqueId(file_unique_type=FileUniqueType.DOCUMENT, media_id=1).encode()
    document = types.Document(file_id=file_id, file_unique_id=file_unique_id,
                              file_name="..\\..\\..\\home\\alice\\.bashrc")

    await client.download_media(types.Message(id=1, document=document))

    _, directory, file_name, *_ = captured[0]
    assert file_name == ".bashrc"
    assert os.path.dirname(os.path.abspath(os.path.join(directory, file_name))) == os.path.abspath(directory)


# ---------------------------------------------------------------------------------------------------------------
# Failed or tampered downloads are not saved as complete files
# ---------------------------------------------------------------------------------------------------------------

CHUNK_SIZE = 1024 * 1024


class FakeMediaSession:
    """Stands in for the sessions get_file() opens: answers each request with the next answer, raising exceptions"""

    def __init__(self, answers):
        self.answers = list(answers)
        self.requests = []
        self.stopped = False

    async def start(self):
        pass

    async def stop(self):
        self.stopped = True

    async def invoke(self, query, *args, **kwargs):
        self.requests.append(query)
        answer = self.answers.pop(0)

        if isinstance(answer, BaseException):
            raise answer

        return answer


def file_part(data: bytes):
    return T.upload.File(type=T.storage.FileUnknown(), mtime=0, bytes=data)


def use_media_sessions(monkeypatch, *sessions):
    """Make the next Session() calls in pyrogram.client return these sessions, in order"""
    created = list(sessions)
    monkeypatch.setattr("pyrogram.client.Session", lambda *args, **kwargs: created.pop(0))


async def client_with_media_sessions(tmp_path, monkeypatch, *sessions):
    client = make_client(tmp_path)
    await client.storage.open()
    use_media_sessions(monkeypatch, *sessions)

    return client


def document_file_id():
    return FileId(file_type=FileType.DOCUMENT, dc_id=2, media_id=1, access_hash=2)


@pytest.mark.asyncio
async def test_complete_download_is_saved(tmp_path, monkeypatch):
    data = os.urandom(CHUNK_SIZE + 10)
    session = FakeMediaSession([file_part(data[:CHUNK_SIZE]), file_part(data[CHUNK_SIZE:])])
    client = await client_with_media_sessions(tmp_path, monkeypatch, session)
    directory = tmp_path / "downloads"

    result = await client.handle_download(
        (document_file_id(), str(directory), "video.mp4", False, len(data), None, ())
    )

    assert result == str(directory / "video.mp4")
    assert (directory / "video.mp4").read_bytes() == data
    assert [p.name for p in directory.iterdir()] == ["video.mp4"]


@pytest.mark.asyncio
async def test_failed_download_is_not_saved(tmp_path, monkeypatch):
    # The connection is lost after the first of three chunks: this used to be saved as a complete, truncated file
    session = FakeMediaSession([file_part(bytes(CHUNK_SIZE)), OSError("connection lost")])
    client = await client_with_media_sessions(tmp_path, monkeypatch, session)
    directory = tmp_path / "downloads"

    result = await client.handle_download(
        (document_file_id(), str(directory), "video.mp4", False, 3 * CHUNK_SIZE, None, ())
    )

    assert result is None
    assert list(directory.iterdir()) == []
    # The media session is kept for the next transfers (see test_media_sessions.py)
    assert client.media_sessions == {2: session} and not session.stopped


@pytest.mark.asyncio
async def test_failed_download_is_raised_to_streams(tmp_path, monkeypatch):
    session = FakeMediaSession([file_part(bytes(CHUNK_SIZE)), OSError("connection lost")])
    client = await client_with_media_sessions(tmp_path, monkeypatch, session)
    chunks = []

    with pytest.raises(OSError, match="connection lost"):
        async for chunk in client.get_file(document_file_id(), 3 * CHUNK_SIZE):
            chunks.append(chunk)

    assert len(chunks) == 1
    assert client.media_sessions == {2: session} and not session.stopped


@pytest.mark.asyncio
async def test_concurrent_downloads_with_the_same_name_do_not_collide(tmp_path, monkeypatch):
    # Both used to write "video.mp4.temp": the second truncated the first one's file, and moving it failed
    data = b"same video"

    class SlowSession(FakeMediaSession):
        async def invoke(self, query, *args, **kwargs):
            # Waiting for the network lets the other download start meanwhile, as with a real connection
            await asyncio.sleep(0.01)
            return await super().invoke(query, *args, **kwargs)

    session = SlowSession([file_part(data), file_part(data)])
    client = await client_with_media_sessions(tmp_path, monkeypatch, session)
    directory = tmp_path / "downloads"
    packet = (document_file_id(), str(directory), "video.mp4", False, len(data), None, ())

    results = await asyncio.gather(client.handle_download(packet), client.handle_download(packet))

    assert results == [str(directory / "video.mp4")] * 2
    assert [p.name for p in directory.iterdir()] == ["video.mp4"]
    assert (directory / "video.mp4").read_bytes() == data


@pytest.mark.asyncio
async def test_download_replaces_an_existing_file(tmp_path, monkeypatch):
    session = FakeMediaSession([file_part(b"new")])
    client = await client_with_media_sessions(tmp_path, monkeypatch, session)
    directory = tmp_path / "downloads"
    directory.mkdir()
    (directory / "video.mp4").write_bytes(b"old content")

    await client.handle_download((document_file_id(), str(directory), "video.mp4", False, 3, None, ()))

    assert (directory / "video.mp4").read_bytes() == b"new"
    assert [p.name for p in directory.iterdir()] == ["video.mp4"]


@pytest.mark.asyncio
async def test_download_named_by_the_sender_keeps_an_existing_file(tmp_path, monkeypatch):
    session = FakeMediaSession([file_part(b"new"), file_part(b"newer")])
    client = await client_with_media_sessions(tmp_path, monkeypatch, session)
    client.PARENT_DIR = tmp_path
    directory = tmp_path / "downloads"
    directory.mkdir()
    (directory / "config.json").write_bytes(b"the bot's own file")
    # The name is the one the sender gave the document
    document = SimpleNamespace(file_id=document_file_id().encode(), file_name="config.json", file_size=3,
                               mime_type="application/json", date=None)

    # It used to replace the file already in the download folder
    first = await client.download_media(document)
    second = await client.download_media(document)

    assert (directory / "config.json").read_bytes() == b"the bot's own file"
    assert (first, second) == (str(directory / "config (1).json"), str(directory / "config (2).json"))
    assert (directory / "config (1).json").read_bytes() == b"new"
    assert (directory / "config (2).json").read_bytes() == b"newer"


@pytest.mark.asyncio
async def test_download_named_by_the_caller_replaces_an_existing_file(tmp_path, monkeypatch):
    session = FakeMediaSession([file_part(b"new")])
    client = await client_with_media_sessions(tmp_path, monkeypatch, session)
    directory = tmp_path / "downloads"
    directory.mkdir()
    (directory / "config.json").write_bytes(b"old content")
    document = SimpleNamespace(file_id=document_file_id().encode(), file_name="sent.json", file_size=3,
                               mime_type="application/json", date=None)

    assert await client.download_media(document, file_name=str(directory / "config.json")) == str(
        directory / "config.json"
    )
    assert (directory / "config.json").read_bytes() == b"new"


@pytest.mark.asyncio
async def test_concurrent_downloads_named_by_the_sender_get_their_own_files(tmp_path, monkeypatch):
    class SlowSession(FakeMediaSession):
        async def invoke(self, query, *args, **kwargs):
            await asyncio.sleep(0.01)
            return await super().invoke(query, *args, **kwargs)

    session = SlowSession([file_part(b"one"), file_part(b"two")])
    client = await client_with_media_sessions(tmp_path, monkeypatch, session)
    directory = tmp_path / "downloads"
    packet = (document_file_id(), str(directory), "video.mp4", False, 3, None, ())

    results = await asyncio.gather(
        client.handle_download(packet, replace=False), client.handle_download(packet, replace=False)
    )

    assert sorted(results) == [str(directory / "video (1).mp4"), str(directory / "video.mp4")]
    assert sorted((directory / name).read_bytes() for name in ("video.mp4", "video (1).mp4")) == [b"one", b"two"]


@pytest.mark.asyncio
async def test_cdn_chunk_failing_its_hash_check_is_not_saved(tmp_path, monkeypatch):
    from pyrogram.errors import CDNFileHashMismatch

    class FakeAuth:
        def __init__(self, *args):
            pass

        async def create(self):
            return bytes(256)

    monkeypatch.setattr("pyrogram.client.Auth", FakeAuth)

    # The CDN sends data whose hash doesn't match the one the main DC gives for it
    tampered = os.urandom(1000)
    redirect = T.upload.FileCdnRedirect(
        dc_id=2, file_token=b"token", encryption_key=bytes(32), encryption_iv=bytes(16), file_hashes=[]
    )
    wrong_hash = T.FileHash(offset=0, limit=CHUNK_SIZE, hash=bytes(32))

    session = FakeMediaSession([])
    cdn_session = FakeMediaSession([])
    client = await client_with_media_sessions(tmp_path, monkeypatch, session, cdn_session)

    def answer():
        session.answers = [redirect, [wrong_hash]]
        cdn_session.answers = [T.upload.CdnFile(bytes=tampered)]

    answer()

    with pytest.raises(CDNFileHashMismatch):
        async for _ in client.get_file(document_file_id(), len(tampered)):
            pass

    # The same (kept) sessions serve the download
    answer()
    directory = tmp_path / "downloads"

    result = await client.handle_download(
        (document_file_id(), str(directory), "video.mp4", False, len(tampered), None, ())
    )

    assert result is None
    assert list(directory.iterdir()) == []
    assert session.answers == [] and cdn_session.answers == []
    assert client.media_sessions == {2: session, ("cdn", 2): cdn_session}


CDN_PART = 128 * 1024
CDN_DATA = os.urandom(2 * CDN_PART + 100)  # Three parts, the last one short: a single chunk, the end of the file


def cdn_hash(offset, data=CDN_DATA):
    return T.FileHash(offset=offset, limit=CDN_PART, hash=sha256(data[offset:offset + CDN_PART]).digest())


async def download_from_cdn(tmp_path, monkeypatch, redirect_hashes, hash_answers, sent=len(CDN_DATA),
                            file_size=len(CDN_DATA), cdn_answers=()):
    """Download CDN_DATA through a CDN, which sends its first *sent* bytes after *cdn_answers*: returns the chunks
    received and the main DC session"""
    class FakeAuth:
        def __init__(self, *args):
            pass

        async def create(self):
            return bytes(256)

    monkeypatch.setattr("pyrogram.client.Auth", FakeAuth)

    key, iv = os.urandom(32), os.urandom(16)
    encrypted = aes.ctr256_encrypt(CDN_DATA, key, bytearray(iv[:-4] + bytes(4)))
    redirect = T.upload.FileCdnRedirect(
        dc_id=2, file_token=b"token", encryption_key=key, encryption_iv=iv, file_hashes=redirect_hashes
    )

    session = FakeMediaSession([redirect, *hash_answers])
    cdn_session = FakeMediaSession([*cdn_answers, T.upload.CdnFile(bytes=encrypted[:sent])])
    client = await client_with_media_sessions(tmp_path, monkeypatch, session, cdn_session)
    chunks = []

    try:
        async for chunk in client.get_file(document_file_id(), file_size):
            chunks.append(chunk)
    finally:
        assert session.answers == []

    return chunks, session


@pytest.mark.asyncio
async def test_cdn_chunk_is_verified_with_hashes_from_the_redirect_and_the_main_dc(tmp_path, monkeypatch):
    chunks, session = await download_from_cdn(
        tmp_path, monkeypatch, [cdn_hash(0)], [[cdn_hash(CDN_PART), cdn_hash(2 * CDN_PART)]]
    )

    assert b"".join(chunks) == CDN_DATA

    # Only the hashes that didn't come with the redirect were asked for
    get_file, get_hashes = session.requests
    assert isinstance(get_hashes, raw.functions.upload.GetCdnFileHashes) and get_hashes.offset == CDN_PART


@pytest.mark.asyncio
@pytest.mark.parametrize("redirect_hashes, hash_answers", [
    # No hash at all: the whole chunk used to be accepted unverified
    ([], [[]]),
    # Only the first part is covered: the others used to be accepted unverified
    ([cdn_hash(0)], [[]]),
    # Hashes of the other parts only
    ([], [[cdn_hash(CDN_PART), cdn_hash(2 * CDN_PART)]]),
    # A hash given for another offset than the one it's used for
    ([], [[T.FileHash(offset=1, limit=CDN_PART, hash=cdn_hash(0).hash)]]),
], ids=["no-hashes", "first-part-only", "other-parts-only", "wrong-offset"])
async def test_cdn_chunk_with_unverified_parts_is_rejected(tmp_path, monkeypatch, redirect_hashes, hash_answers):
    from pyrogram.errors import CDNFileHashMismatch

    with pytest.raises(CDNFileHashMismatch, match="a hash is given for every part"):
        await download_from_cdn(tmp_path, monkeypatch, redirect_hashes, hash_answers)


@pytest.mark.asyncio
@pytest.mark.parametrize("hash_answers, file_size", [
    # Telegram gave a hash for the part the CDN left out
    ([[cdn_hash(CDN_PART), cdn_hash(2 * CDN_PART)]], 0),
    # No hash is left over, but the file is shorter than Telegram says
    ([[cdn_hash(CDN_PART)]], len(CDN_DATA)),
], ids=["hash-left-over", "shorter-than-its-size"])
async def test_cdn_file_ended_early_at_a_part_boundary_is_rejected(tmp_path, monkeypatch, hash_answers, file_size):
    from pyrogram.errors import CDNFileHashMismatch

    # Every part sent matches its hash, so the shortened file used to be accepted as complete
    with pytest.raises(CDNFileHashMismatch, match="the CDN sent the whole file"):
        await download_from_cdn(
            tmp_path, monkeypatch, [cdn_hash(0)], hash_answers, sent=2 * CDN_PART, file_size=file_size
        )


@pytest.mark.asyncio
async def test_cdn_file_that_cant_be_reuploaded_fails_the_download(tmp_path, monkeypatch):
    from pyrogram.errors import VolumeLocNotFound

    # The download used to end there, as if the file were complete (and empty)
    with pytest.raises(VolumeLocNotFound):
        await download_from_cdn(
            tmp_path, monkeypatch, [], [VolumeLocNotFound()],
            cdn_answers=[T.upload.CdnFileReuploadNeeded(request_token=b"request")]
        )


@pytest.mark.asyncio
async def test_cdn_file_that_cant_be_reuploaded_is_not_saved(tmp_path, monkeypatch):
    from pyrogram.errors import VolumeLocNotFound

    class FakeAuth:
        def __init__(self, *args):
            pass

        async def create(self):
            return bytes(256)

    monkeypatch.setattr("pyrogram.client.Auth", FakeAuth)

    redirect = T.upload.FileCdnRedirect(
        dc_id=2, file_token=b"token", encryption_key=bytes(32), encryption_iv=bytes(16), file_hashes=[]
    )
    session = FakeMediaSession([redirect, VolumeLocNotFound()])
    cdn_session = FakeMediaSession([T.upload.CdnFileReuploadNeeded(request_token=b"request")])
    client = await client_with_media_sessions(tmp_path, monkeypatch, session, cdn_session)
    directory = tmp_path / "downloads"

    result = await client.handle_download((document_file_id(), str(directory), "video.mp4", False, 10, None, ()))

    # An empty "video.mp4" used to be saved and its path returned
    assert result is None
    assert list(directory.iterdir()) == []


# ---------------------------------------------------------------------------------------------------------------
# Markdown parser denial of service
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_markdown_links_parse_in_linear_time():
    parser = Parser(None)
    text = "[a](" * 1024  # 4096 characters, the maximum length of a message

    start = time.perf_counter()
    await parser.parse(text, enums.ParseMode.MARKDOWN)

    assert time.perf_counter() - start < 1  # was about 8 seconds


@pytest.mark.asyncio
async def test_markdown_links_still_parse():
    result = await Parser(None).parse("see [docs](https://example.com/a?b=1) and ![👍](tg://emoji?id=5)",
                                      enums.ParseMode.MARKDOWN)

    assert result["message"] == "see docs and 👍"
    assert [type(e) for e in result["entities"]] == [T.MessageEntityTextUrl, T.MessageEntityCustomEmoji]
    assert result["entities"][0].url == "https://example.com/a?b=1"


# ---------------------------------------------------------------------------------------------------------------
# Session file permissions
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.skipif(os.name == "nt", reason="POSIX file permissions")
@pytest.mark.asyncio
async def test_session_file_is_private(tmp_path):
    storage = FileStorage("private", tmp_path)
    await storage.open()
    await storage.close()

    assert stat.S_IMODE(os.stat(tmp_path / "private.session").st_mode) == 0o600


@pytest.mark.skipif(os.name == "nt", reason="POSIX file permissions")
@pytest.mark.asyncio
async def test_existing_readable_session_file_is_restricted(tmp_path):
    storage = FileStorage("shared", tmp_path)
    await storage.open()
    await storage.close()
    os.chmod(tmp_path / "shared.session", 0o644)

    storage = FileStorage("shared", tmp_path)
    await storage.open()
    await storage.close()

    assert stat.S_IMODE(os.stat(tmp_path / "shared.session").st_mode) == 0o600


# ---------------------------------------------------------------------------------------------------------------
# Uploading the session file by path
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["my_account.session", "/srv/bot/bot.session", "x.session-journal", "A.SESSION"])
def test_session_files_are_not_uploaded_by_path(tmp_path, path):
    with pytest.raises(ValueError):
        make_client(tmp_path)._check_uploadable_path(path)


def test_regular_files_can_be_uploaded_by_path(tmp_path):
    make_client(tmp_path)._check_uploadable_path("photo.jpg")


class FakeMongoDatabase:
    """Like Motor/async_pymongo databases: any attribute is a collection, and it isn't a path"""

    def __getattr__(self, name):
        return f"collection {name}"


def test_storages_without_a_database_path_can_upload_by_path(tmp_path):
    # MongoStorage.database is a database object: comparing it to the path used to raise TypeError on every upload
    client = make_client(tmp_path)
    client.storage = SimpleNamespace(database=FakeMongoDatabase())

    client._check_uploadable_path("photo.jpg")


def test_own_database_is_not_uploaded_by_path_whatever_its_name(tmp_path):
    client = make_client(tmp_path)
    client.storage = SimpleNamespace(database=tmp_path / "accounts.db")

    with pytest.raises(ValueError):
        client._check_uploadable_path(str(tmp_path / "accounts.db"))

    client._check_uploadable_path(str(tmp_path / "other.db"))


# ---------------------------------------------------------------------------------------------------------------
# MTProto: integrity is verified before parsing
# ---------------------------------------------------------------------------------------------------------------

AUTH_KEY = bytes(random.Random(1).getrandbits(8) for _ in range(256))
AUTH_KEY_ID = sha1(AUTH_KEY).digest()[-8:]
SESSION_ID = b"\x01" * 8


def server_packet(body: bytes, tamper_msg_key: bool = False) -> bytes:
    """Encrypt a message the way the server does (incoming direction)."""
    msg_id = (int(time.time()) << 32) | 1  # server message ids are odd
    data = b"\x00" * 8 + SESSION_ID + msg_id.to_bytes(8, "little") + (1).to_bytes(4, "little") \
        + len(body).to_bytes(4, "little") + body
    data += os.urandom(-(len(data) + 12) % 16 + 12)

    msg_key = sha256(AUTH_KEY[96:96 + 32] + data).digest()[8:24]
    aes_key, aes_iv = mtproto.kdf(AUTH_KEY, msg_key, False)

    if tamper_msg_key:
        msg_key = bytes(16)

    return AUTH_KEY_ID + msg_key + aes.ige256_encrypt(data, aes_key, aes_iv)


def test_unpack_accepts_valid_messages():
    message = mtproto.unpack(BytesIO(server_packet(T.Pong(msg_id=5, ping_id=6).write())),
                             SESSION_ID, AUTH_KEY, AUTH_KEY_ID)

    assert isinstance(message.body, T.Pong) and message.body.ping_id == 6


def test_unpack_rejects_tampered_messages_before_parsing():
    # Corrupting the last ciphertext block only garbles the padding (AES-IGE errors propagate forward), so the
    # header and the body still decrypt: without the integrity check the message would be accepted.
    packet = bytearray(server_packet(b"\xef\xbe\xad\xde" + b"\x00" * 12))
    packet[-1] ^= 0xff

    with pytest.raises(SecurityCheckMismatch):
        mtproto.unpack(BytesIO(bytes(packet)), SESSION_ID, AUTH_KEY, AUTH_KEY_ID)


def test_unpack_rejects_wrong_msg_key():
    with pytest.raises(SecurityCheckMismatch):
        mtproto.unpack(BytesIO(server_packet(T.Pong(msg_id=5, ping_id=6).write(), tamper_msg_key=True)),
                       SESSION_ID, AUTH_KEY, AUTH_KEY_ID)


def test_unpack_rejects_truncated_ciphertext():
    packet = server_packet(T.Pong(msg_id=5, ping_id=6).write())[:-3]

    with pytest.raises(SecurityCheckMismatch):
        mtproto.unpack(BytesIO(packet), SESSION_ID, AUTH_KEY, AUTH_KEY_ID)


def test_unknown_constructor_does_not_leak_content():
    secret = b"secret-message-content".ljust(32, b"\x00")

    message = mtproto.unpack(BytesIO(server_packet(b"\xef\xbe\xad\xde" + secret)), SESSION_ID, AUTH_KEY, AUTH_KEY_ID)

    # Nothing but the constructor is kept, so nothing else can be logged
    assert message.body.constructor == 0xdeadbeef
    assert "secret" not in str(message) + repr(message)


# ---------------------------------------------------------------------------------------------------------------
# unknown_errors.txt
# ---------------------------------------------------------------------------------------------------------------

def raise_unknown_error():
    with pytest.raises(UnknownError):
        RPCError.raise_it(T.RpcError(error_code=999, error_message="SOMETHING_NEW"), raw.functions.help.GetConfig)


def test_unknown_errors_file_size_is_limited(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(rpc_error, "UNKNOWN_ERRORS_MAX_SIZE", 1000)

    for _ in range(200):  # about 14 KB of lines
        raise_unknown_error()

    current, previous = tmp_path / "unknown_errors.txt", tmp_path / "unknown_errors.txt.1"
    assert previous.stat().st_size >= 1000
    assert current.stat().st_size < 1000 + 100 and previous.stat().st_size < 1000 + 100
    assert "SOMETHING_NEW" in current.read_text(encoding="utf-8")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["unknown_errors.txt", "unknown_errors.txt.1"]


def test_unwritable_unknown_errors_file_does_not_hide_the_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "unknown_errors.txt").mkdir()  # opening it for writing fails on every platform

    raise_unknown_error()


# ---------------------------------------------------------------------------------------------------------------
# 2FA (SRP) parameter validation
# ---------------------------------------------------------------------------------------------------------------

def srp_password(p=prime.CURRENT_DH_PRIME, g=3, B=None):
    if B is None:
        B = pow(g, random.getrandbits(2048), p)

    algo = T.PasswordKdfAlgoSHA256SHA256PBKDF2HMACSHA512iter100000SHA256ModPow(
        salt1=b"salt1", salt2=b"salt2", g=g, p=p.to_bytes(256, "big")
    )
    return T.account.Password(new_algo=algo, new_secure_algo=T.SecurePasswordKdfAlgoUnknown(),
                              secure_random=b"", current_algo=algo, srp_B=B.to_bytes(256, "big"), srp_id=7)


def test_srp_accepts_telegram_parameters():
    check = utils.compute_password_check(srp_password(), "password")

    assert check.srp_id == 7 and len(check.A) == 256 and len(check.M1) == 32


@pytest.mark.parametrize("password", [
    srp_password(p=prime.CURRENT_DH_PRIME - 2),  # unknown prime
    srp_password(g=2),  # generator not valid for the prime
    srp_password(B=1),  # B outside the safe range
    srp_password(B=prime.CURRENT_DH_PRIME - 1),
])
def test_srp_rejects_unsafe_parameters(password):
    with pytest.raises(SecurityCheckMismatch):
        utils.compute_password_check(password, "password")


def test_new_password_hash_with_telegram_parameters():
    algo = srp_password().new_algo
    new_hash = utils.compute_new_password_hash(algo, "new password")

    assert algo.salt1.startswith(b"salt1") and len(algo.salt1) == 5 + 32
    x = utils.btoi(utils.compute_password_hash(algo, "new password"))
    assert new_hash == utils.itob(pow(3, x, prime.CURRENT_DH_PRIME))


UNSAFE_NEW_ALGOS = [
    srp_password(p=prime.CURRENT_DH_PRIME - 2).new_algo,
    srp_password(g=2).new_algo,
    T.PasswordKdfAlgoUnknown(),
]


@pytest.mark.parametrize("algo", UNSAFE_NEW_ALGOS)
def test_new_password_hash_rejects_unsafe_parameters(algo):
    with pytest.raises(SecurityCheckMismatch):
        utils.compute_new_password_hash(algo, "new password")


def client_answering_password(tmp_path, password):
    client = make_client(tmp_path)
    requests = []

    async def invoke(query, *args, **kwargs):
        requests.append(query)
        return password if isinstance(query, raw.functions.account.GetPassword) else True

    client.invoke = invoke

    return client, requests


@pytest.mark.asyncio
@pytest.mark.parametrize("algo", UNSAFE_NEW_ALGOS)
@pytest.mark.parametrize("method", ["enable", "change"])
async def test_new_password_is_not_set_with_unsafe_parameters(tmp_path, method, algo):
    # The new password used to be hashed with whatever new_algo the server sent, and sent
    password = srp_password()
    password.new_algo = algo
    password.has_password = method == "change"
    client, requests = client_answering_password(tmp_path, password)

    with pytest.raises(SecurityCheckMismatch):
        if method == "enable":
            await client.enable_cloud_password("new password")
        else:
            await client.change_cloud_password("password", "new password")

    assert not any(isinstance(r, raw.functions.account.UpdatePasswordSettings) for r in requests)


@pytest.mark.asyncio
@pytest.mark.parametrize("arguments, hint", [({}, "old hint"), ({"new_hint": "new"}, "new"), ({"new_hint": ""}, "")],
                         ids=["kept", "changed", "removed"])
async def test_changing_the_password_keeps_its_hint(tmp_path, arguments, hint):
    password = srp_password()
    password.has_password = True
    password.hint = "old hint"
    client, requests = client_answering_password(tmp_path, password)

    # Without a new hint the old one was removed, without a word
    await client.change_cloud_password("password", "new password", **arguments)

    (update,) = [r for r in requests if isinstance(r, raw.functions.account.UpdatePasswordSettings)]
    assert update.new_settings.hint == hint


PASSWORD_METHODS = {
    "check_password": lambda client: client.check_password("password"),
    "enable_cloud_password": lambda client: client.enable_cloud_password("new password"),
    "change_cloud_password": lambda client: client.change_cloud_password("password", "new password"),
    "remove_cloud_password": lambda client: client.remove_cloud_password("password"),
    "transfer_chat_ownership": lambda client: client.transfer_chat_ownership(-100123, 5, "password"),
    "request_callback_answer": lambda client: client.request_callback_answer("me", 1, "data", password="password"),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("method", PASSWORD_METHODS)
async def test_password_hashing_does_not_block_the_event_loop(tmp_path, monkeypatch, method):
    # 100000 PBKDF2 rounds took the event loop for a noticeable time: no other update or request could run meanwhile
    loop_thread = threading.get_ident()
    hashed_in = []
    compute_password_hash = utils.compute_password_hash

    def recording_compute_password_hash(*args):
        hashed_in.append(threading.get_ident())
        return compute_password_hash(*args)

    monkeypatch.setattr(utils, "compute_password_hash", recording_compute_password_hash)

    password = srp_password()
    password.has_password = method in ("change_cloud_password", "remove_cloud_password")
    client, requests = client_answering_password(tmp_path, password)
    await client.storage.open()

    async def invoke(query, *args, **kwargs):
        requests.append(query)
        if isinstance(query, raw.functions.account.GetPassword):
            return password
        if isinstance(query, raw.functions.auth.CheckPassword):
            # Read back from bytes, like data received from Telegram
            return TLObject.read(BytesIO(T.auth.Authorization(user=T.User(id=1)).write()))
        return True

    async def resolve_peer(peer_id):
        if peer_id == -100123:
            return T.InputPeerChannel(channel_id=123, access_hash=1)
        return T.InputPeerUser(user_id=5, access_hash=1) if peer_id == 5 else T.InputPeerSelf()

    client.invoke = invoke
    client.resolve_peer = resolve_peer

    await PASSWORD_METHODS[method](client)

    assert hashed_in and loop_thread not in hashed_in


@pytest.mark.asyncio
async def test_new_password_is_set_with_telegram_parameters(tmp_path):
    client, requests = client_answering_password(tmp_path, srp_password())

    assert await client.enable_cloud_password("new password", hint="hint") is True

    update = requests[-1]
    assert isinstance(update, raw.functions.account.UpdatePasswordSettings)
    assert len(update.new_settings.new_password_hash) == 256
    assert len(update.new_settings.new_algo.salt1) == 5 + 32


# ---------------------------------------------------------------------------------------------------------------
# Auth key exchange against a fake Telegram server
# ---------------------------------------------------------------------------------------------------------------

def _is_probable_prime(n, rounds=20):
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29):
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d, s = d // 2, s + 1
    for _ in range(rounds):
        x = pow(random.randrange(2, n - 1), d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _random_prime(bits):
    while True:
        candidate = random.getrandbits(bits) | (1 << (bits - 1)) | 1
        if _is_probable_prime(candidate):
            return candidate


@pytest.fixture(scope="module")
def server_rsa_key():
    """A test RSA key standing in for Telegram's server key."""
    e = 65537
    while True:
        p, q = _random_prime(1024), _random_prime(1024)
        n, phi = p * q, (p - 1) * (q - 1)
        if n.bit_length() == 2048 and phi % e:
            return n, e, pow(e, -1, phi)


def rsa_pad_decrypt(encrypted_data: bytes, rsa_key) -> bytes:
    """Undo RSA_PAD the way the server does, verifying its hash; returns the padded inner data."""
    n, _, d = rsa_key
    key_aes_encrypted = pow(int.from_bytes(encrypted_data, "big"), d, n).to_bytes(256, "big")
    temp_key_xor, aes_encrypted = key_aes_encrypted[:32], key_aes_encrypted[32:]
    temp_key = bytes(a ^ b for a, b in zip(temp_key_xor, sha256(aes_encrypted).digest()))

    data_with_hash = aes.ige256_decrypt(aes_encrypted, temp_key, bytes(32))
    data_with_padding = data_with_hash[:192][::-1]
    assert data_with_hash[192:] == sha256(temp_key + data_with_padding).digest(), "RSA_PAD hash mismatch"

    return data_with_padding


@pytest.mark.parametrize("length", [0, 1, 100, 144])
def test_rsa_pad_round_trip(server_rsa_key, monkeypatch, length):
    monkeypatch.setattr(rsa, "server_public_keys", {1: rsa.PublicKey(server_rsa_key[0], server_rsa_key[1])})
    data = os.urandom(length)

    encrypted = rsa.pad_and_encrypt(data, 1)

    assert len(encrypted) == 256
    assert rsa_pad_decrypt(encrypted, server_rsa_key)[:length] == data
    assert rsa.pad_and_encrypt(data, 1) != encrypted  # randomized: a new temporary key and padding every time


def test_server_public_key_fingerprints_match_their_keys():
    # https://core.telegram.org/mtproto/auth_key: the lower 64 bits of SHA1(n, e) serialized as TL bytes
    for fingerprint, key in rsa.server_public_keys.items():
        serialized = Bytes(key.m.to_bytes(256, "big")) + Bytes(key.e.to_bytes(3, "big"))
        assert int.from_bytes(sha1(serialized).digest()[-8:], "little", signed=True) == fingerprint


def test_current_server_keys_are_known_and_preferred():
    # Telegram only accepts RSA_PAD data encrypted with its current keys, also listed by TDLib.
    # Without them no new auth key can be created.
    assert list(rsa.server_public_keys)[:2] == [
        -3414540481677951611,  # production
        -5595554452916591101,  # test servers
    ]


def test_rsa_pad_rejects_oversized_data(server_rsa_key, monkeypatch):
    monkeypatch.setattr(rsa, "server_public_keys", {1: rsa.PublicKey(server_rsa_key[0], server_rsa_key[1])})

    with pytest.raises(ValueError):
        rsa.pad_and_encrypt(bytes(145), 1)


class FakeTelegramServer:
    """Plays the server side of https://core.telegram.org/mtproto/auth_key over a fake connection."""

    FINGERPRINT = 1234567890
    OLD_FINGERPRINT = 987654321

    def __init__(self, rsa_key, mode="ok"):
        self.n, self.e, self.d = rsa_key
        self.mode = mode
        self.received = []
        self.auth_key = None
        # Seconds the server's clock is ahead of the local one
        self.skew = 0

    # Connection interface used by Auth
    async def connect(self):
        pass

    async def close(self):
        pass

    async def send(self, packet: bytes):
        self.received.append(TLObject.read(BytesIO(packet[20:])))

    async def recv(self) -> bytes:
        if self.mode == "transport_error" and isinstance(self.received[-1], raw.functions.ReqDHParams):
            return (-404).to_bytes(4, "little", signed=True)

        return bytes(20) + self.respond(self.received[-1]).write()

    def respond(self, request):
        if isinstance(request, raw.functions.ReqPqMulti) and self.mode == "prime_pq":
            # The biggest prime below 2^64
            return T.ResPQ(nonce=request.nonce, server_nonce=1, pq=(2 ** 64 - 59).to_bytes(8, "big"),
                           server_public_key_fingerprints=[self.FINGERPRINT])

        if isinstance(request, raw.functions.ReqPqMulti):
            self.nonce = request.nonce
            self.server_nonce = int.from_bytes(os.urandom(16), "little", signed=True)
            pq = 2 ** 70 + 1 if self.mode == "huge_pq" else _random_prime(31) * _random_prime(31)
            # Like Telegram, which also lists older keys that it no longer accepts for RSA_PAD
            fingerprints = [self.OLD_FINGERPRINT, self.FINGERPRINT] if self.mode == "old_key_first" else [self.FINGERPRINT]
            return T.ResPQ(nonce=self.nonce, server_nonce=self.server_nonce,
                           pq=pq.to_bytes((pq.bit_length() + 7) // 8, "big"),
                           server_public_key_fingerprints=fingerprints)

        if isinstance(request, raw.functions.ReqDHParams):
            inner = TLObject.read(BytesIO(rsa_pad_decrypt(request.encrypted_data, (self.n, self.e, self.d))))
            assert isinstance(inner, T.PQInnerDataDc)
            self.inner_dc = inner.dc

            new_nonce = inner.new_nonce.to_bytes(32, "little", signed=True)
            server_nonce = self.server_nonce.to_bytes(16, "little", signed=True)
            self.new_nonce = new_nonce
            self.tmp_key = sha1(new_nonce + server_nonce).digest() + sha1(server_nonce + new_nonce).digest()[:12]
            self.tmp_iv = (sha1(server_nonce + new_nonce).digest()[12:] + sha1(new_nonce + new_nonce).digest()
                           + new_nonce[:4])

            dh_prime = prime.CURRENT_DH_PRIME if self.mode != "bad_prime" else prime.CURRENT_DH_PRIME - 2
            self.a = int.from_bytes(os.urandom(256), "big")
            g_a = pow(3, self.a, prime.CURRENT_DH_PRIME)

            answer = T.ServerDHInnerData(nonce=self.nonce, server_nonce=self.server_nonce, g=3,
                                         dh_prime=dh_prime.to_bytes(256, "big"), g_a=g_a.to_bytes(256, "big"),
                                         server_time=int(time.time() + self.skew)).write()
            answer_with_hash = sha1(answer).digest() + answer
            answer_with_hash += os.urandom(-len(answer_with_hash) % 16)

            return T.ServerDHParamsOk(nonce=self.nonce, server_nonce=self.server_nonce,
                                      encrypted_answer=aes.ige256_encrypt(answer_with_hash, self.tmp_key, self.tmp_iv))

        if isinstance(request, raw.functions.SetClientDHParams):
            decrypted = aes.ige256_decrypt(request.encrypted_data, self.tmp_key, self.tmp_iv)
            inner = TLObject.read(BytesIO(decrypted[20:]))
            self.auth_key = pow(int.from_bytes(inner.g_b, "big"), self.a, prime.CURRENT_DH_PRIME).to_bytes(256, "big")

            if self.mode == "gen_fail":
                return T.DhGenFail(nonce=self.nonce, server_nonce=self.server_nonce, new_nonce_hash3=0)

            aux_hash = sha1(self.auth_key).digest()[:8]
            new_nonce_hash1 = int.from_bytes(sha1(self.new_nonce + b"\x01" + aux_hash).digest()[4:20],
                                             "little", signed=True)
            if self.mode == "bad_hash":
                new_nonce_hash1 ^= 1

            return T.DhGenOk(nonce=self.nonce, server_nonce=self.server_nonce, new_nonce_hash1=new_nonce_hash1)

        raise AssertionError(f"unexpected request {request}")


@pytest.fixture
def fake_server_auth(server_rsa_key, monkeypatch):
    monkeypatch.setattr(rsa, "server_public_keys", {
        FakeTelegramServer.FINGERPRINT: rsa.PublicKey(server_rsa_key[0], server_rsa_key[1]),
        # A key the client also knows but the server can't decrypt with, like Telegram's older keys
        FakeTelegramServer.OLD_FINGERPRINT: rsa.PublicKey(_random_prime(1024) * _random_prime(1024), 65537),
    })
    monkeypatch.setattr(Auth, "MAX_RETRIES", 0)

    def make(mode, test_mode=False):
        server = FakeTelegramServer(server_rsa_key, mode)
        client = SimpleNamespace(ipv6=False, alt_port=False, proxy=None, protocol_factory=None,
                                 connection_factory=lambda **kwargs: server)
        return Auth(client, dc_id=2, test_mode=test_mode), server

    return make


@pytest.mark.asyncio
async def test_auth_key_exchange_succeeds(fake_server_auth):
    auth, server = fake_server_auth("ok")

    auth_key = await auth.create()

    assert len(auth_key) == 256 and auth_key == server.auth_key
    assert server.inner_dc == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("skew, synchronized", [
    # A clock a few minutes slow: Telegram accepts our msg_ids, so it never says so, but its answers look too new
    (120, True),
    (-400, True),
    # Within the msg_id time window: nothing to correct
    (10, False),
], ids=["slow-clock", "fast-clock", "close-enough"])
async def test_auth_key_exchange_takes_the_servers_time_when_the_clock_is_off(fake_server_auth, monkeypatch, skew,
                                                                               synchronized):
    monkeypatch.setattr(MsgId, "server_time_offset", 0)
    auth, server = fake_server_auth("ok")
    server.skew = skew

    await auth.create()

    if synchronized:
        assert abs(MsgId.server_time_offset - skew) < 2
    else:
        assert MsgId.server_time_offset == 0


@pytest.mark.asyncio
async def test_auth_key_exchange_prefers_the_current_key(fake_server_auth):
    # The server lists an older key first; the client must still use the current one
    auth, server = fake_server_auth("old_key_first")

    auth_key = await auth.create()

    assert auth_key == server.auth_key
    assert server.received[1].public_key_fingerprint == FakeTelegramServer.FINGERPRINT


@pytest.mark.asyncio
async def test_auth_key_exchange_reports_transport_errors(fake_server_auth):
    auth, _ = fake_server_auth("transport_error")

    with pytest.raises(ConnectionError, match="-404"):
        await auth.create()


@pytest.mark.asyncio
async def test_auth_key_exchange_names_the_test_dc(fake_server_auth):
    auth, server = fake_server_auth("ok", test_mode=True)

    await auth.create()

    assert server.inner_dc == 10002


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["bad_hash", "gen_fail"])
async def test_auth_key_exchange_requires_key_confirmation(fake_server_auth, mode):
    auth, _ = fake_server_auth(mode)

    with pytest.raises(SecurityCheckMismatch):
        await auth.create()


@pytest.mark.asyncio
async def test_bad_dh_parameters_are_rejected_before_sending_g_b(fake_server_auth):
    auth, server = fake_server_auth("bad_prime")

    with pytest.raises(SecurityCheckMismatch):
        await auth.create()

    assert not any(isinstance(r, raw.functions.SetClientDHParams) for r in server.received)


@pytest.mark.asyncio
async def test_oversized_pq_is_rejected_instead_of_factorized(fake_server_auth):
    auth, _ = fake_server_auth("huge_pq")

    with pytest.raises(SecurityCheckMismatch):
        await asyncio.wait_for(auth.create(), timeout=10)


# ---------------------------------------------------------------------------------------------------------------
# Data that isn't authenticated yet, or is bigger than it can be
# ---------------------------------------------------------------------------------------------------------------

def answer(body: bytes) -> BytesIO:
    """An answer during the key exchange, which anyone on the network path can make up"""
    return BytesIO(bytes(20) + body)


VECTOR = (0x1cb5c415).to_bytes(4, "little")
RES_PQ = T.ResPQ.ID.to_bytes(4, "little") + bytes(32) + b"\x01\x0f\0\0" + VECTOR


@pytest.mark.parametrize("count", [1, 1_000_000, 2 ** 31 - 1, 2 ** 32 - 1], ids=["one", "million", "max", "negative"])
def test_vector_with_more_items_than_data_is_refused(count):
    # A 68-byte packet made a list of as many items as it said, up to two billion
    with pytest.raises(ValueError, match="vector"):
        Auth.unpack(answer(RES_PQ + count.to_bytes(4, "little")), T.ResPQ)


def test_vectors_are_read_up_to_their_last_item():
    fingerprints = [1, -2, 3]
    body = T.ResPQ(nonce=1, server_nonce=2, pq=b"\x0f", server_public_key_fingerprints=fingerprints).write()
    bare = VECTOR + (2).to_bytes(4, "little") + bytes(8)

    assert Auth.unpack(answer(body), T.ResPQ).server_public_key_fingerprints == fingerprints
    assert TLObject.read(BytesIO(bare)) == [0, 0]


def test_only_the_expected_answer_is_read_during_the_key_exchange():
    packed = GzipPacked(T.ResPQ(nonce=1, server_nonce=2, pq=b"\x0f", server_public_key_fingerprints=[])).write()

    for body in (packed, T.Pong(msg_id=1, ping_id=1).write(), b""):
        with pytest.raises(SecurityCheckMismatch):
            Auth.unpack(answer(body), T.ResPQ)


def test_compressed_data_is_limited(monkeypatch):
    monkeypatch.setattr(GzipPacked, "MAX_SIZE", 1000)

    def packed(size):
        return BytesIO(GzipPacked(T.DataJSON(data="x" * size)).write())

    assert len(TLObject.read(packed(900)).data) == 900

    # A few KB could unpack to gigabytes
    with pytest.raises(ValueError, match="compressed"):
        TLObject.read(packed(2000))


@pytest.mark.asyncio
async def test_pq_that_is_not_two_small_primes_does_not_stop_the_client(fake_server_auth, monkeypatch):
    auth, server = fake_server_auth("prime_pq")
    ticks = []

    async def tick():
        while True:
            ticks.append(time.perf_counter())
            await asyncio.sleep(0.01)

    ticking = asyncio.create_task(tick())
    start = time.perf_counter()

    # Looking for the factors of a big prime took hours, in which nothing else in the process ran
    with pytest.raises(SecurityCheckMismatch):
        await asyncio.wait_for(auth.create(), 30)

    ticking.cancel()
    assert time.perf_counter() - start < 20
    assert max(b - a for a, b in zip(ticks, ticks[1:])) < 1


def test_pq_of_two_32_bit_primes_is_always_factorized():
    p, q = 4294967279, 4294967291

    for _ in range(20):
        assert prime.decompose(p * q) in (p, q)


@pytest.mark.asyncio
@pytest.mark.parametrize("transport, header", [
    (TCPIntermediate, struct.pack("<i", 2 ** 31 - 1)), (TCPIntermediate, struct.pack("<i", -5)),
    (TCPFull, struct.pack("<I", 2 ** 32 - 1)), (TCPFull, struct.pack("<I", 4)),
], ids=["intermediate-big", "intermediate-negative", "full-big", "full-small"])
async def test_packets_of_an_impossible_length_end_the_connection(transport, header):
    connection = transport(ipv6=False, proxy=None)
    connection.reader = asyncio.StreamReader()
    connection.reader.feed_data(header + bytes(64))

    assert await asyncio.wait_for(connection.recv(), 1) is None
