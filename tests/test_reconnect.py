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

"""Connecting and reconnecting: sessions against a fake Telegram that speaks encrypted MTProto"""

import asyncio
import logging
import os
import struct
import time
from hashlib import sha1, sha256
from io import BytesIO
from types import SimpleNamespace

import pytest
import pytest_asyncio

from pyrogram import raw
from pyrogram.crypto import aes
from pyrogram.crypto.mtproto import kdf
from pyrogram.errors import ApiIdInvalid, InternalServerError, ServiceUnavailable, Unauthorized
from pyrogram.raw.core import Message
from pyrogram.session import Session

T = raw.types
F = raw.functions

CONTAINER = 0x73F1F8DC
UNKNOWN = struct.pack("<I", 0xDEADBEEF) + b"secret content.."


class Telegram:
    """Accepts connections and answers the requests sent over them"""

    def __init__(self):
        self.auth_key = os.urandom(256)
        self.connections = []
        self.connect_error = None
        # The answer to InitConnection: an (error_code, error_message), or None to accept it
        self.refusal = None
        self.counter = 0
        self.updates = []
        # What arrived, in order
        self.requests = []
        self.received_msg_ids = set()
        # Requests that get lost on the way, and ones that are carried out but whose answer gets lost
        self.lose_requests = False
        self.lose_answers = False
        self.client = SimpleNamespace(
            name="test", connection_factory=self.connection, ipv6=False, alt_port=False, proxy=None,
            protocol_factory=None, disconnect_handler=None, storage=SimpleNamespace(api_id=self.api_id),
            app_version="", device_model="", system_version="", system_lang_code="", lang_code="", lang_pack="",
            handle_updates=self.handle_updates
        )

    async def api_id(self):
        return 1

    async def handle_updates(self, update):
        self.updates.append(update)

    def connection(self, **kwargs):
        connection = Connection(self)
        self.connections.append(connection)
        return connection

    def session(self):
        return Session(self.client, 2, self.auth_key, False)

    @property
    def open(self):
        return [connection for connection in self.connections if connection.is_open]

    def msg_id(self):
        self.counter += 4
        return (int(time.time()) << 32) + self.counter + 1

    def answer(self, message):
        query = message.body

        if isinstance(query, T.MsgsStateReq):
            # 2: not received, 4 + 32: received and carried out
            states = bytes(36 if i in self.received_msg_ids else 2 for i in query.msg_ids)
            return T.MsgsStateInfo(req_msg_id=message.msg_id, info=states).write()

        if isinstance(query, F.Ping):
            return T.Pong(msg_id=message.msg_id, ping_id=query.ping_id).write()

        if isinstance(query, F.InvokeWithLayer):
            result = (
                T.RpcError(error_code=self.refusal[0], error_message=self.refusal[1]) if self.refusal
                else T.Pong(msg_id=0, ping_id=0)
            )
            return T.RpcResult(req_msg_id=message.msg_id, result=result).write()

        return None


class Connection:
    def __init__(self, server):
        self.server = server
        self.is_open = False
        self.broken = False
        self.packets = asyncio.Queue()
        self.session_id = None

    async def connect(self):
        await asyncio.sleep(0.02)

        if self.server.connect_error:
            raise self.server.connect_error

        self.is_open = True

    async def close(self):
        self.is_open = False
        self.packets.put_nowait(None)

    def drop(self):
        """The network goes away: nothing can be sent or received any more"""
        self.broken = True
        self.packets.put_nowait(None)

    async def recv(self):
        return await self.packets.get()

    async def send(self, payload):
        if self.broken or not self.is_open:
            raise OSError("Connection lost")

        key, iv = kdf(self.server.auth_key, payload[8:24], True)
        data = BytesIO(aes.ige256_decrypt(payload[24:], key, iv))
        data.read(8)
        self.session_id = data.read(8)
        message = Message.read(data)

        if self.server.lose_requests:
            return

        self.server.requests.append(message.body)
        self.server.received_msg_ids.add(message.msg_id)
        answer = self.server.answer(message)

        if answer is not None and not self.server.lose_answers:
            self.deliver(answer)

    def deliver(self, body, seq_no=0, msg_id=None):
        """Send a serialized message to the client, encrypted like Telegram does"""
        auth_key = self.server.auth_key
        msg_id = msg_id or self.server.msg_id()
        data = bytes(8) + self.session_id + struct.pack("<qii", msg_id, seq_no, len(body)) + body
        data += os.urandom(-(len(data) + 12) % 16 + 12)
        msg_key = sha256(auth_key[96:128] + data).digest()[8:24]
        key, iv = kdf(auth_key, msg_key, False)
        self.packets.put_nowait(sha1(auth_key).digest()[-8:] + msg_key + aes.ige256_encrypt(data, key, iv))


@pytest_asyncio.fixture
async def telegram():
    yield Telegram()

    # Whatever the test left running (e.g. a session that still tries to connect) must not outlive it
    tasks = asyncio.all_tasks() - {asyncio.current_task()}

    for task in tasks:
        task.cancel()

    await asyncio.gather(*tasks, return_exceptions=True)


# ---------------------------------------------------------------------------------------------------------------
# Reconnecting
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_a_lost_connection_is_replaced_by_one(telegram, monkeypatch):
    monkeypatch.setattr(Session, "PING_INTERVAL", 0.05)
    session = telegram.session()
    await session.start()
    (first,) = telegram.connections

    async def send(payload):
        # The lost connection is noticed twice, by the ping on its way and when receiving: each used to reconnect
        first.drop()
        await asyncio.sleep(0.02)
        raise OSError("Connection lost")

    first.send = send
    await asyncio.sleep(0.5)

    assert len(telegram.connections) == 2
    assert telegram.open == [session.connection]
    assert session.is_started.is_set()
    assert isinstance(await session.send(F.Ping(ping_id=5), timeout=1), T.Pong)


@pytest.mark.asyncio
async def test_overlapping_restarts_open_one_connection(telegram):
    session = telegram.session()
    await session.start()

    await asyncio.wait_for(asyncio.gather(session.restart(), session.restart(), session.restart()), 5)

    assert len(telegram.connections) == 2
    assert telegram.open == [session.connection]


@pytest.mark.asyncio
async def test_a_connection_lost_while_starting_is_replaced(telegram):
    answer = telegram.answer

    def answer_and_drop(message):
        # The answer that completes the start still arrives, but nothing after it does
        if isinstance(message.body, F.InvokeWithLayer) and len(telegram.connections) == 1:
            asyncio.get_running_loop().call_soon(telegram.connections[0].drop)

        return answer(message)

    telegram.answer = answer_and_drop
    session = telegram.session()
    await asyncio.wait_for(session.start(), 5)

    assert len(telegram.connections) == 2
    assert telegram.open == [session.connection]
    # The session used to start on the dead connection, which only the next ping noticed, after 5 seconds. Requests
    # used up their retries in the meantime
    assert isinstance(await asyncio.wait_for(session.invoke(F.Ping(ping_id=5), retries=0), 1), T.Pong)


@pytest.mark.asyncio
async def test_a_session_stopped_while_it_reconnects_stays_stopped(telegram):
    session = telegram.session()
    await session.start()

    telegram.connections[0].drop()
    await asyncio.sleep(0.01)
    # Only the connection of that moment used to be closed: the one being made stayed open for good
    await asyncio.wait_for(session.stop(), 5)
    await asyncio.sleep(0.2)

    assert telegram.open == []
    assert not session.is_started.is_set()


@pytest.mark.asyncio
async def test_a_session_stopped_by_its_disconnect_handler_stays_stopped(telegram):
    session = telegram.session()
    await session.start()
    calls = []

    async def disconnect_handler(_):
        calls.append(True)

        if len(calls) == 1:
            await session.stop()

    telegram.client.disconnect_handler = disconnect_handler
    telegram.connections[0].drop()
    await asyncio.sleep(0.2)

    assert calls == [True, True]
    assert len(telegram.connections) == 1 and telegram.open == []


# ---------------------------------------------------------------------------------------------------------------
# Connecting fails
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_a_refused_client_is_an_error(telegram):
    telegram.refusal = (400, "API_ID_INVALID")

    # It used to connect again at once, forever: start() never returned and never said why
    with pytest.raises(ApiIdInvalid):
        await asyncio.wait_for(telegram.session().start(), 2)

    assert len(telegram.connections) == 1 and not telegram.open


@pytest.fixture
def delays(monkeypatch):
    """The waits between connections, which take no time in the test"""
    delays = []
    sleep = asyncio.sleep

    async def fake_sleep(delay, *args):
        if delay >= 1:
            delays.append(delay)
            delay = 0.001

        await sleep(delay, *args)

    monkeypatch.setattr("pyrogram.session.session.asyncio.sleep", fake_sleep)
    return delays


async def until_attempts(telegram, count):
    async def wait():
        while len(telegram.connections) < count:
            await asyncio.sleep(0.005)

    await asyncio.wait_for(wait(), 5)


@pytest.mark.asyncio
async def test_connecting_again_waits_longer_each_time(telegram, delays):
    telegram.connect_error = ConnectionError("unreachable")
    start = asyncio.create_task(telegram.session().start())

    await until_attempts(telegram, 7)
    waited = delays[:6]

    # Back online: the same start() connects
    telegram.connect_error = None
    await asyncio.wait_for(start, 5)

    assert waited == [1, 2, 4, 8, 15, 15]
    assert len(telegram.open) == 1


@pytest.mark.asyncio
async def test_connecting_again_waits_as_long_as_telegram_asks(telegram, delays):
    telegram.refusal = (420, "FLOOD_WAIT_30")
    start = asyncio.create_task(telegram.session().start())

    await until_attempts(telegram, 2)
    telegram.refusal = None
    await asyncio.wait_for(start, 5)

    assert delays[:1] == [30]


@pytest.mark.asyncio
async def test_a_running_client_keeps_trying_to_reconnect(telegram, delays):
    # A client that was accepted before is not given up for an error while reconnecting: nobody would see it
    session = telegram.session()
    await session.start()
    telegram.refusal = (400, "API_ID_INVALID")

    telegram.connections[0].drop()
    await until_attempts(telegram, 4)
    telegram.refusal = None
    await asyncio.wait_for(session.is_started.wait(), 5)

    assert delays[:2] == [1, 2]
    assert len(telegram.open) == 1


@pytest.mark.asyncio
async def test_a_client_whose_login_is_gone_stops_reconnecting(telegram, delays, caplog):
    session = telegram.session()
    await session.start()
    telegram.refusal = (401, "SESSION_REVOKED")

    telegram.connections[0].drop()
    await asyncio.sleep(0.2)

    assert len(telegram.connections) == 2 and telegram.open == [] and delays == []
    assert "SESSION_REVOKED" in caplog.text


# ---------------------------------------------------------------------------------------------------------------
# Messages Hawkgram can't read, e.g. from a newer layer
# ---------------------------------------------------------------------------------------------------------------

def container(telegram, *bodies):
    messages = b"".join(struct.pack("<qii", telegram.msg_id(), 1, len(body)) + body for body in bodies)
    return struct.pack("<Ii", CONTAINER, len(bodies)) + messages


@pytest.mark.asyncio
async def test_messages_sent_together_with_an_unknown_one_are_read(telegram, caplog):
    session = telegram.session()
    await session.start()
    (connection,) = telegram.connections
    telegram.answer = lambda message: container(
        telegram, UNKNOWN, T.Pong(msg_id=message.msg_id, ping_id=5).write(), T.UpdatesTooLong().write()
    )

    with caplog.at_level(logging.DEBUG, logger="pyrogram"):
        # The answer was lost with the unknown message, and the client reconnected
        assert isinstance(await session.send(F.Ping(ping_id=5), timeout=1), T.Pong)
        await asyncio.sleep(0.1)

    assert [type(update) for update in telegram.updates] == [T.UpdatesTooLong]
    assert telegram.connections == [connection] and connection.is_open
    # All three are acknowledged: Telegram sends a message again until it is
    assert len(session.pending_acks) == 3
    assert "0xdeadbeef" in caplog.text and "secret" not in caplog.text


@pytest.mark.asyncio
async def test_an_unknown_message_on_its_own_does_not_cut_the_connection(telegram):
    session = telegram.session()
    await session.start()
    (connection,) = telegram.connections

    connection.deliver(UNKNOWN, seq_no=1)
    await asyncio.sleep(0.1)

    assert telegram.connections == [connection] and connection.is_open
    assert telegram.updates == []
    assert len(session.pending_acks) == 1
    assert isinstance(await session.send(F.Ping(ping_id=5), timeout=1), T.Pong)


# ---------------------------------------------------------------------------------------------------------------
# Requests that were waiting for their answer when the connection was lost
# ---------------------------------------------------------------------------------------------------------------

async def ask_and_lose_the_connection(telegram, session):
    """Send a request whose connection is lost before its answer comes; returns the task waiting for the answer"""
    request = asyncio.create_task(session.invoke(F.Ping(ping_id=5), timeout=3))
    await asyncio.sleep(0.05)
    telegram.lose_requests = telegram.lose_answers = False
    telegram.connections[0].drop()

    return request


def pings(telegram):
    return [query for query in telegram.requests if isinstance(query, F.Ping) and query.ping_id == 5]


@pytest.mark.asyncio
async def test_a_request_that_never_arrived_is_sent_again_after_reconnecting(telegram):
    session = telegram.session()
    await session.start()
    telegram.lose_requests = True

    request = await ask_and_lose_the_connection(telegram, session)

    # It used to wait for an answer until its timeout, 15 seconds by default
    assert isinstance(await asyncio.wait_for(request, 1.5), T.Pong)
    assert len(pings(telegram)) == 1


@pytest.mark.asyncio
async def test_a_request_that_arrived_is_not_carried_out_twice(telegram):
    session = telegram.session()
    await session.start()
    telegram.lose_answers = True

    request = await ask_and_lose_the_connection(telegram, session)
    await asyncio.sleep(1)
    assert len(pings(telegram)) == 1 and not request.done()

    # Telegram sends an answer again until it is acknowledged
    (msg_id,) = session.results
    telegram.connections[-1].deliver(T.Pong(msg_id=msg_id, ping_id=5).write())
    assert isinstance(await asyncio.wait_for(request, 1), T.Pong)


# ---------------------------------------------------------------------------------------------------------------
# Messages about messages
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("message", [
    T.BadServerSalt(bad_msg_id=4, bad_msg_seqno=0, error_code=48, new_server_salt=777),
    T.NewSessionCreated(first_msg_id=4, unique_id=1, server_salt=777),
], ids=["rejected-ping", "new-session"])
async def test_a_new_salt_is_used_without_a_request_waiting_for_it(telegram, message):
    session = telegram.session()
    await session.start()

    # Nothing waits for the answer to a ping. Its new salt was ignored, so every ping after it was rejected as well
    telegram.connections[0].deliver(message.write())
    await asyncio.sleep(0.05)

    assert session.salt == 777


@pytest.mark.asyncio
async def test_a_message_received_again_is_acknowledged_and_ignored(telegram):
    session = telegram.session()
    await session.start()
    (connection,) = telegram.connections
    msg_id = telegram.msg_id()

    connection.deliver(T.UpdatesTooLong().write(), seq_no=1, msg_id=msg_id)
    await asyncio.sleep(0.05)
    session.pending_acks.clear()  # Acknowledged, but Telegram had already sent it again
    connection.deliver(T.UpdatesTooLong().write(), seq_no=1, msg_id=msg_id)
    await asyncio.sleep(0.05)

    # It used to close the connection
    assert telegram.connections == [connection] and connection.is_open
    assert len(telegram.updates) == 1
    assert session.pending_acks == {msg_id}


@pytest.mark.asyncio
async def test_a_message_received_again_after_reconnecting_is_ignored(telegram):
    session = telegram.session()
    await session.start()
    msg_id = telegram.msg_id()
    telegram.connections[0].deliver(T.UpdatesTooLong().write(), seq_no=1, msg_id=msg_id)
    await asyncio.sleep(0.05)
    session.pending_acks.clear()

    await session.restart()
    telegram.connections[1].deliver(T.UpdatesTooLong().write(), seq_no=1, msg_id=msg_id)
    await asyncio.sleep(0.05)

    assert len(telegram.connections) == 2 and len(telegram.open) == 1
    assert len(telegram.updates) == 1


@pytest.mark.asyncio
async def test_a_message_older_than_the_others_but_new_is_handled(telegram):
    session = telegram.session()
    older = telegram.msg_id()
    await session.start()
    (connection,) = telegram.connections

    # E.g. an update from before the connection was lost, sent again after the first answers on the new one
    connection.deliver(T.UpdatesTooLong().write(), seq_no=1, msg_id=older)
    await asyncio.sleep(0.05)

    assert telegram.connections == [connection] and connection.is_open
    assert len(telegram.updates) == 1


@pytest.mark.asyncio
async def test_messages_too_old_to_remember_are_ignored(telegram, monkeypatch):
    monkeypatch.setattr(Session, "STORED_MSG_IDS_MAX_SIZE", 10)
    session = telegram.session()
    await session.start()
    (connection,) = telegram.connections
    old = telegram.msg_id()
    connection.deliver(T.UpdatesTooLong().write(), msg_id=old)

    for _ in range(20):
        connection.deliver(T.UpdatesTooLong().write())

    await asyncio.sleep(0.1)
    # Whether it was received before can't be known any more: a replayed message must not be handled
    connection.deliver(T.UpdatesTooLong().write(), msg_id=old)
    await asyncio.sleep(0.05)

    assert len(telegram.updates) == 21
    assert len(session.stored_msg_ids) <= 11 and connection.is_open


@pytest.mark.asyncio
async def test_a_few_messages_are_acknowledged_too(telegram, monkeypatch):
    monkeypatch.setattr(Session, "PING_INTERVAL", 0.05)
    session = telegram.session()
    await session.start()
    msg_ids = [telegram.msg_id() for _ in range(3)]

    for msg_id in msg_ids:
        telegram.connections[0].deliver(T.UpdatesTooLong().write(), seq_no=1, msg_id=msg_id)

    await asyncio.sleep(0.3)

    # Below 10 they were never acknowledged, and Telegram sent them again and again
    acks = [query for query in telegram.requests if isinstance(query, T.MsgsAck)]
    assert [sorted(ack.msg_ids) for ack in acks] == [msg_ids]
    assert not session.pending_acks


@pytest.mark.asyncio
async def test_messages_that_arrive_while_others_are_acknowledged_are_not_forgotten(telegram):
    session = telegram.session()
    await session.start()
    (connection,) = telegram.connections
    session.pending_acks.add(1)
    send = connection.send

    async def send_while_a_message_arrives(payload):
        session.pending_acks.add(5)
        await send(payload)

    connection.send = send_while_a_message_arrives
    await session.send_acks()

    assert [query.msg_ids for query in telegram.requests if isinstance(query, T.MsgsAck)] == [[1]]
    assert session.pending_acks == {5}


# ---------------------------------------------------------------------------------------------------------------
# Errors of Telegram's servers
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("error", [InternalServerError(), ServiceUnavailable()], ids=["500", "503"])
async def test_requests_wait_longer_each_time_telegrams_servers_fail(telegram, monkeypatch, error):
    session = telegram.session()
    session.is_started.set()
    delays = []
    sleep = asyncio.sleep

    async def fake_sleep(delay):
        delays.append(delay)
        await sleep(0)

    async def send(*args, **kwargs):
        raise error

    monkeypatch.setattr("pyrogram.session.session.asyncio.sleep", fake_sleep)
    session.send = send

    with pytest.raises(type(error)):
        await session.invoke(F.Ping(ping_id=1), retries=6)

    # All ten retries used to be over after five seconds
    assert delays == [0.5, 1, 2, 4, 4, 4]


# ---------------------------------------------------------------------------------------------------------------
# Telegram doesn't know the login any more (transport error 404)
# ---------------------------------------------------------------------------------------------------------------

AUTH_KEY_NOT_FOUND = struct.pack("<i", -404)


@pytest.fixture
def disconnections(telegram):
    calls = []

    async def disconnect_handler(_):
        calls.append(True)

    telegram.client.disconnect_handler = disconnect_handler
    return calls


@pytest.mark.asyncio
async def test_the_disconnect_handler_is_called_when_the_login_is_gone(telegram, disconnections, caplog):
    session = telegram.session()
    await session.start()

    # Nothing happened until a ping failed, and then the error ended everything before the handler was called
    telegram.connections[0].packets.put_nowait(AUTH_KEY_NOT_FOUND)
    await asyncio.sleep(0.2)

    assert disconnections == [True]
    assert len(telegram.connections) == 1 and telegram.open == []
    assert "Auth key not found" in caplog.text


@pytest.mark.asyncio
async def test_a_session_whose_login_is_gone_can_be_stopped(telegram, disconnections, caplog):
    session = telegram.session()
    await session.start()
    telegram.connections[0].packets.put_nowait(AUTH_KEY_NOT_FOUND)

    # Raised Unauthorized, so Client.stop() ended before it closed the storage. Once in the middle of it, once after it
    await asyncio.sleep(0)
    await session.stop()
    await session.stop()

    assert disconnections and telegram.open == []
    assert "Auth key not found" in caplog.text


@pytest.mark.asyncio
async def test_starting_with_a_login_that_is_gone_is_an_error(telegram, monkeypatch):
    monkeypatch.setattr(Session, "START_TIMEOUT", 0.1)
    connect = Connection.connect

    async def connect_and_refuse(self):
        await connect(self)
        self.packets.put_nowait(AUTH_KEY_NOT_FOUND)

    monkeypatch.setattr(Connection, "connect", connect_and_refuse)

    with pytest.raises(Unauthorized, match="Auth key not found"):
        await asyncio.wait_for(telegram.session().start(), 5)

    assert len(telegram.connections) == 1 and telegram.open == []
