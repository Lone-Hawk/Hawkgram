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

"""Media sessions that aren't used close their connection, and connect again for the next request"""

import asyncio

import pytest

import pyrogram
from pyrogram import raw
from pyrogram.session import Session
from . import test_reconnect

T = raw.types
F = raw.functions

telegram = test_reconnect.telegram  # The fixture


async def ping(session, **kwargs):
    return await asyncio.wait_for(session.invoke(F.Ping(ping_id=5), **kwargs), 2)


async def started_session(telegram):
    session = telegram.session()
    await session.start()

    return session


@pytest.mark.asyncio
async def test_a_suspended_session_connects_again_for_the_next_request(telegram):
    session = await started_session(telegram)
    auth_key = session.auth_key

    await session.suspend()
    assert telegram.open == [] and not session.is_started.is_set()
    # Nothing but a request opens it again
    await asyncio.sleep(0.1)
    assert len(telegram.connections) == 1

    assert isinstance(await ping(session), T.Pong)
    assert len(telegram.connections) == 2 and telegram.open == [session.connection]
    # The same login: it needs neither a key exchange nor an authorization
    assert session.auth_key is auth_key


@pytest.mark.asyncio
async def test_requests_made_at_once_open_one_connection(telegram):
    session = await started_session(telegram)
    await session.suspend()

    answers = await asyncio.gather(*(ping(session) for _ in range(5)))

    assert all(isinstance(answer, T.Pong) for answer in answers)
    assert len(telegram.connections) == 2 and len(telegram.open) == 1


@pytest.mark.asyncio
async def test_a_request_made_while_the_connection_is_being_closed(telegram):
    session = await started_session(telegram)
    (connection,) = telegram.connections
    close = connection.close

    async def slow_close():
        # Only for the session that is being closed: connecting again must wait for it, or both work on one connection
        connection.close = close
        await asyncio.sleep(0.05)
        await close()

    connection.close = slow_close
    suspending = asyncio.create_task(session.suspend())
    await asyncio.sleep(0.02)

    assert isinstance(await ping(session), T.Pong)
    await asyncio.wait_for(suspending, 1)
    assert telegram.open == [session.connection] and session.connection is not connection
    assert session.is_started.is_set()


@pytest.mark.asyncio
async def test_a_stopped_session_is_not_opened_by_a_request(telegram, monkeypatch):
    monkeypatch.setattr(Session, "WAIT_TIMEOUT", 0.05)
    session = await started_session(telegram)
    await session.suspend()
    await session.stop()

    with pytest.raises(OSError):
        await ping(session, retries=0)

    assert len(telegram.connections) == 1


@pytest.mark.asyncio
async def test_only_a_session_that_is_not_used_is_idle(telegram):
    session = await started_session(telegram)
    assert not session.is_idle(0.1)
    await asyncio.sleep(0.15)
    assert session.is_idle(0.1)

    # Using it starts the time again
    await ping(session)
    assert not session.is_idle(0.1)

    # A request that waits for its answer, however long
    telegram.lose_answers = True
    request = asyncio.create_task(ping(session, timeout=1.5, retries=0))
    await asyncio.sleep(0.15)
    assert not session.is_idle(0.1)
    request.cancel()
    await asyncio.gather(request, return_exceptions=True)
    assert session.is_idle(0.1)

    # One that is reconnecting, or is closed already
    telegram.lose_answers = False
    telegram.connections[0].drop()
    await asyncio.sleep(0.01)
    assert not session.is_idle(0)
    await asyncio.wait_for(session.is_started.wait(), 1)
    await session.suspend()
    assert not session.is_idle(0)


def new_client(tmp_path, **kwargs):
    return pyrogram.Client("idle", api_id=1, api_hash="0" * 32, in_memory=True, no_updates=True,
                           workdir=str(tmp_path), **kwargs)


async def running_client(telegram, tmp_path, **kwargs):
    """A client with its main session and two media sessions"""
    client = new_client(tmp_path, **kwargs)
    client.is_connected = True
    await client.storage.open()
    client.session = await started_session(telegram)
    client.media_sessions = {2: await started_session(telegram), (2, 1): await started_session(telegram)}
    await client.initialize()

    return client


@pytest.mark.asyncio
async def test_the_client_closes_idle_media_sessions_only(telegram, tmp_path):
    client = await running_client(telegram, tmp_path, media_session_idle_timeout=0.2)
    main, used, unused = client.session, client.media_sessions[2], client.media_sessions[2, 1]

    for _ in range(10):
        await ping(used)
        await asyncio.sleep(0.05)

    assert main.is_started.is_set() and used.is_started.is_set() and not unused.is_started.is_set()
    assert len(telegram.open) == 2

    # It is still there for the next transfer
    assert await client._get_media_session(2, connection=1) is unused
    assert isinstance(await ping(unused), T.Pong)

    await asyncio.wait_for(client.terminate(), 2)
    assert telegram.open == [main.connection] and client.media_sessions == {}


@pytest.mark.asyncio
async def test_media_sessions_can_be_kept_open(telegram, tmp_path):
    client = await running_client(telegram, tmp_path, media_session_idle_timeout=None)
    await asyncio.sleep(0.2)

    assert len(telegram.open) == 3
    await asyncio.wait_for(client.terminate(), 2)


@pytest.mark.asyncio
async def test_an_error_does_not_end_the_closing_of_idle_sessions(telegram, tmp_path, caplog):
    client = await running_client(telegram, tmp_path, media_session_idle_timeout=0.1)
    broken, other = client.media_sessions.values()

    async def suspend():
        raise RuntimeError("can't be closed")

    broken.suspend = suspend
    await asyncio.sleep(0.4)

    assert not other.is_started.is_set()
    assert "can't be closed" in caplog.text
    await asyncio.wait_for(client.terminate(), 2)


def test_idle_media_sessions_are_closed_after_ten_minutes_by_default(tmp_path):
    assert new_client(tmp_path).media_session_idle_timeout == 600


@pytest.mark.parametrize("timeout", [0, -1])
def test_an_invalid_idle_timeout_is_refused(tmp_path, timeout):
    with pytest.raises(ValueError, match="media_session_idle_timeout"):
        new_client(tmp_path, media_session_idle_timeout=timeout)
