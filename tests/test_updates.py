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

"""Updates that were missed, and updates whose details can't be fetched"""

import asyncio

import pytest
import pytest_asyncio

import pyrogram
from pyrogram import raw, utils
from pyrogram.errors import ChannelPrivate, FloodWait, PeerIdInvalid
from pyrogram.handlers import MessageHandler
from .test_layer_229 import FakeClient, raw_channel, raw_user, updates, wire

T = raw.types
F = raw.functions

CHANNEL = 1234
OTHER_CHANNEL = 5678
CHANNEL_ID = utils.get_channel_id(CHANNEL)
OTHER_CHANNEL_ID = utils.get_channel_id(OTHER_CHANNEL)


class UpdatesClient(FakeClient):
    """A client whose requests are answered by *answer*, a function of the request"""

    def __init__(self):
        super().__init__()
        self.no_updates = False
        self.answer = lambda query: True

    async def invoke(self, query, *args, **kwargs):
        self.requests.append(wire(query))
        await asyncio.sleep(0)
        answer = self.answer(query)

        if isinstance(answer, Exception):
            raise answer

        return wire(answer)

    def received(self):
        """The ids of the messages handed to the handlers, in order"""
        ids = []

        while not self.dispatcher.updates_queue.empty():
            update, _, _ = self.dispatcher.updates_queue.get_nowait()

            if hasattr(update, "message"):
                ids.append(update.message.id)

        return ids

    def requested(self, kind):
        return [request for request in self.requests if isinstance(request, kind)]

    async def states(self):
        return {state[0]: tuple(state[1:3]) for state in await self.storage.update_state() or []}


@pytest_asyncio.fixture
async def client():
    client = UpdatesClient()
    await client.storage.open()

    return client


def channel_message(message_id):
    return T.Message(id=message_id, peer_id=T.PeerChannel(channel_id=CHANNEL), date=1, message="hi")


def private_message(message_id):
    return T.Message(id=message_id, peer_id=T.PeerUser(user_id=11), date=1, message="hi")


def new_channel_message(message_id, pts):
    return T.UpdateNewChannelMessage(message=channel_message(message_id), pts=pts, pts_count=1)


def new_private_message(message_id, pts):
    return T.UpdateNewMessage(message=private_message(message_id), pts=pts, pts_count=1)


def channel_too_long(pts):
    return wire(updates(T.UpdateChannelTooLong(channel_id=CHANNEL, pts=pts)))


def channel_difference(pts, *message_ids, final=True):
    return T.updates.ChannelDifference(
        pts=pts, final=final, new_messages=[channel_message(i) for i in message_ids], other_updates=[],
        chats=[raw_channel(CHANNEL)], users=[]
    )


def state(pts, qts=0):
    return T.updates.State(pts=pts, qts=qts, date=1, seq=0, unread_count=0)


def difference(pts, *message_ids, qts=0):
    return T.updates.Difference(
        new_messages=[private_message(i) for i in message_ids], new_encrypted_messages=[], other_updates=[], chats=[],
        users=[], state=state(pts, qts)
    )


def difference_slice(pts, *message_ids):
    return T.updates.DifferenceSlice(
        new_messages=[private_message(i) for i in message_ids], new_encrypted_messages=[], other_updates=[], chats=[],
        users=[], intermediate_state=state(pts)
    )


async def settle():
    """Let the recovery started by an update finish"""
    for _ in range(50):
        await asyncio.sleep(0)


# ---------------------------------------------------------------------------------------------------------------
# The details of a sender can't be fetched
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("error", [TimeoutError("Request timed out"), FloodWait(60), PeerIdInvalid()],
                         ids=["timeout", "flood-wait", "unknown-peer"])
async def test_messages_are_delivered_when_the_senders_details_cant_be_fetched(client, error):
    sender = raw_user(11)
    sender.min = True
    client.answer = lambda query: error

    # The error used to leave handle_updates: this message and every one after it in the batch were lost
    await client.handle_updates(wire(updates(*(new_channel_message(i, 10 + i) for i in (1, 2, 3)), users=[sender])))

    assert client.requested(F.updates.GetChannelDifference)
    assert client.received() == [1, 2, 3]


# ---------------------------------------------------------------------------------------------------------------
# Telegram says that too many updates were missed
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_updates_missed_in_a_channel_are_fetched(client):
    client.answer = lambda query: channel_difference(50, 2, 3)

    await client.handle_updates(wire(updates(new_channel_message(1, 10))))
    await client.handle_updates(channel_too_long(pts=50))
    await settle()

    # From the last update received, whose state used to be replaced by the one in UpdateChannelTooLong
    assert [request.pts for request in client.requested(F.updates.GetChannelDifference)] == [10]
    assert client.received() == [1, 2, 3]
    assert (await client.states())[CHANNEL_ID][0] == 50


@pytest.mark.asyncio
async def test_updates_missed_in_private_chats_are_fetched(client):
    client.answer = lambda query: state(15, 3) if isinstance(query, F.updates.GetState) else difference(15, 2, 3, qts=3)

    await client.handle_updates(wire(updates(new_private_message(1, 10))))
    await client.handle_updates(T.UpdatesTooLong())
    await settle()

    # With qts=0, Telegram could send updates again that were handled long ago
    assert [(r.pts, r.qts) for r in client.requested(F.updates.GetDifference)] == [(10, 3)]
    assert client.received() == [1, 2, 3]
    assert (await client.states())[0] == (15, 3)


@pytest.mark.asyncio
async def test_missed_updates_are_fetched_from_the_last_qts_received(client):
    client.answer = lambda query: difference(15, qts=9)

    await client.handle_updates(wire(updates(new_private_message(1, 10))))
    await client.handle_updates(
        T.UpdateShort(update=T.UpdateBotStopped(user_id=11, date=1, stopped=True, qts=7), date=1)
    )
    await client.handle_updates(T.UpdatesTooLong())
    await settle()

    assert [(r.pts, r.qts) for r in client.requested(F.updates.GetDifference)] == [(10, 7)]


@pytest.mark.asyncio
async def test_missed_updates_from_before_this_run_are_not_fetched(client):
    # Left by an earlier run. With skip_updates=True (the default), what came in while the client was off is skipped
    await client.storage.update_state((0, 5, None, 1, None))
    await client.storage.update_state((CHANNEL_ID, 5, None, 1, None))
    client.answer = lambda query: state(40, 4)

    await client.handle_updates(T.UpdatesTooLong())
    await client.handle_updates(channel_too_long(pts=50))
    await settle()

    assert not client.requested(F.updates.GetDifference)
    assert not client.requested(F.updates.GetChannelDifference)
    # What comes next is counted from the present
    assert await client.states() == {0: (40, 4), CHANNEL_ID: (50, None)}


@pytest.mark.asyncio
async def test_missed_updates_are_fetched_once_at_a_time(client):
    client.answer = lambda query: channel_difference(50, 2)

    await client.handle_updates(wire(updates(new_channel_message(1, 10))))
    await asyncio.gather(client.handle_updates(channel_too_long(50)), client.handle_updates(channel_too_long(50)))
    await settle()

    assert len(client.requested(F.updates.GetChannelDifference)) == 1


@pytest.mark.asyncio
async def test_a_message_waiting_for_its_senders_details_is_not_fetched_again(client):
    sender = raw_user(11)
    sender.min = True
    details = asyncio.Event()
    invoke = client.invoke

    async def slow_details(query, *args, **kwargs):
        if isinstance(query.filter, T.ChannelMessagesFilter):
            await details.wait()
        return await invoke(query, *args, **kwargs)

    client.invoke = slow_details
    client.answer = lambda query: channel_difference(50)

    waiting = asyncio.create_task(client.handle_updates(wire(updates(new_channel_message(1, 10), users=[sender]))))
    await settle()
    await client.handle_updates(channel_too_long(pts=50))
    await settle()
    details.set()
    await waiting

    (missed, _) = client.requested(F.updates.GetChannelDifference)
    assert missed.pts == 10
    assert client.received() == [1]


# ---------------------------------------------------------------------------------------------------------------
# recover_gaps
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_a_long_channel_gap_is_recovered_whole(client):
    await client.storage.update_state((CHANNEL_ID, 10, None, 1, None))
    # Users get at most 100 updates at a time: only the last answer is final
    client.answer = lambda query: channel_difference(query.pts + 1, query.pts + 1, final=query.pts == 12)

    assert await client.recover_gaps() == (3, 0)
    assert client.received() == [11, 12, 13]


@pytest.mark.asyncio
async def test_a_long_private_gap_is_recovered_whole(client):
    await client.storage.update_state((0, 10, None, 1, None))
    answers = [T.updates.DifferenceTooLong(pts=20), difference_slice(21, 1), difference(22, 2)]
    client.answer = lambda query: answers.pop(0)

    # DifferenceTooLong says where to go on from: it used to end the recovery
    assert await client.recover_gaps() == (2, 0)
    assert [r.pts for r in client.requested(F.updates.GetDifference)] == [10, 20, 21]


@pytest.mark.asyncio
async def test_recovering_remembers_where_it_got_to(client):
    await client.storage.update_state((CHANNEL_ID, 10, None, 1, None))
    client.answer = lambda query: channel_difference(13, 1)

    await client.recover_gaps()

    # The state was deleted: stopped before the chat's next update, the client skipped the next gap
    assert (await client.states())[CHANNEL_ID][0] == 13


@pytest.mark.asyncio
@pytest.mark.parametrize("error, kept", [
    (TimeoutError("Request timed out"), True), (FloodWait(60), True), (PeerIdInvalid(), False),
    (ChannelPrivate(), False)
], ids=["timeout", "flood-wait", "unknown-peer", "left-channel"])
async def test_one_failing_chat_does_not_keep_the_client_from_starting(client, error, kept):
    await client.storage.update_state((OTHER_CHANNEL_ID, 5, None, 1, None))
    await client.storage.update_state((CHANNEL_ID, 10, None, 1, None))
    client.skip_updates = False
    received = []

    async def on_message(_, message):
        received.append(message.id)

    client.add_handler(MessageHandler(on_message))
    client.answer = lambda query: channel_difference(11, 1) if query.channel.channel_id == CHANNEL else error

    # dispatcher.start() is a part of Client.start(), which failed with the error
    await client.dispatcher.start()
    await client.dispatcher.stop()

    assert received == [1]
    # A chat that may work again is tried the next time, one that can't be read any more is forgotten
    assert (OTHER_CHANNEL_ID in await client.states()) is kept


# ---------------------------------------------------------------------------------------------------------------
# Updates come in faster than they are handled
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_updates_that_do_not_fit_in_the_queue_are_dropped(client, caplog):
    client.max_queued_updates = 3

    # All of them were kept, until the program ran out of memory
    await client.handle_updates(wire(updates(*(new_private_message(i, 10 + i) for i in range(1, 6)))))
    await client.handle_updates(T.UpdateShort(update=T.UpdateConfig(), date=1))

    assert client.dispatcher.updates_queue.qsize() == 3
    assert caplog.text.count("queue of updates is full") == 1

    # With room again, updates are handled as usual
    assert client.received() == [1, 2, 3]
    await client.handle_updates(wire(updates(new_private_message(6, 16))))

    assert client.received() == [6]
    assert "3 updates were dropped" in caplog.text


@pytest.mark.asyncio
async def test_the_queue_can_be_unlimited(client):
    client.max_queued_updates = None

    await client.handle_updates(wire(updates(*(new_private_message(i, 10 + i) for i in range(1, 6)))))

    assert client.received() == [1, 2, 3, 4, 5]


@pytest.mark.asyncio
async def test_recovered_updates_wait_for_room_in_the_queue(client):
    await client.storage.update_state((CHANNEL_ID, 10, None, 1, None))
    client.skip_updates = False
    client.max_queued_updates = 2
    client.answer = lambda query: channel_difference(30, *range(1, 21))
    received, sizes = [], []

    async def on_message(_, message):
        # Without the None for each worker that stop() puts there
        sizes.append(sum(item is not None for item in client.dispatcher.updates_queue._queue))
        await asyncio.sleep(0)
        received.append(message.id)

    client.add_handler(MessageHandler(on_message))

    # Telegram keeps these, so none of them has to be dropped
    await asyncio.wait_for(client.dispatcher.start(), 10)
    await client.dispatcher.stop()

    assert sorted(received) == list(range(1, 21))
    assert max(sizes) <= 2


@pytest.mark.asyncio
async def test_recovering_without_workers_does_not_wait_forever(client):
    await client.storage.update_state((CHANNEL_ID, 10, None, 1, None))
    client.max_queued_updates = 2
    client.answer = lambda query: channel_difference(30, 1, 2, 3)

    # E.g. with no_updates: nothing would ever make room
    await asyncio.wait_for(client.recover_gaps(), 1)

    assert client.received() == [1, 2]


@pytest.mark.asyncio
async def test_the_client_stops_with_a_full_queue(client):
    client.max_queued_updates = 1
    release = asyncio.Event()

    async def on_message(_, message):
        await release.wait()

    client.add_handler(MessageHandler(on_message))
    await client.dispatcher.start()
    await client.handle_updates(wire(updates(*(new_private_message(i, 10 + i) for i in range(1, 99)))))
    stopping = asyncio.create_task(client.dispatcher.stop())
    await asyncio.sleep(0.01)
    release.set()

    await asyncio.wait_for(stopping, 5)


def test_the_size_of_the_queue_is_checked():
    with pytest.raises(ValueError, match="max_queued_updates"):
        pyrogram.Client("test", in_memory=True, max_queued_updates=0)
