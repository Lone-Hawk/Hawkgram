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

"""Handlers that wait for an answer (ask, listen...) must not keep the bot from handling everything else"""

import asyncio

import pytest
import pytest_asyncio

from pyrogram import filters, raw
from pyrogram.dispatcher import Dispatcher
from pyrogram.handlers import MessageHandler
from .test_layer_229 import FakeClient, raw_user, wire

T = raw.types

WORKERS = 2
USERS = [11, 12, 13, 14]  # More than there are workers


class Bot(FakeClient):
    """A bot with two workers, given messages as if Telegram sent them. *seen* lists what its handlers handled"""

    def __init__(self):
        super().__init__()
        self.no_updates = False
        self.workers = WORKERS
        self.seen = []
        self.last_id = 0

    async def send_message(self, *args, **kwargs):
        return None

    def receive(self, user_id, text):
        self.last_id += 1
        message = T.Message(id=self.last_id, peer_id=T.PeerUser(user_id=user_id), date=1, message=text)
        self.put(T.UpdateNewMessage(message=message, pts=1, pts_count=1), user_id)

    def press_button(self, user_id, data):
        # The message the button belongs to is fetched
        self.responses = [T.messages.Messages(
            messages=[T.Message(id=1, peer_id=T.PeerUser(user_id=user_id), date=1, message="menu")], topics=[],
            chats=[], users=[raw_user(user_id)]
        )]
        self.put(T.UpdateBotCallbackQuery(
            query_id=1, user_id=user_id, peer=T.PeerUser(user_id=user_id), msg_id=1, chat_instance=1, data=data
        ), user_id)

    def put(self, update, user_id):
        self.dispatcher.updates_queue.put_nowait((wire(update), {user_id: wire(raw_user(user_id))}, {}))

    async def until_seen(self, *texts):
        async def wait():
            while not set(texts) <= set(self.seen):
                await asyncio.sleep(0.005)

        try:
            await asyncio.wait_for(wait(), 1)
        except asyncio.TimeoutError:
            pytest.fail(f"The bot is stuck: waiting for {texts}, only {self.seen} handled")


@pytest_asyncio.fixture
async def bot():
    bot = Bot()
    await bot.storage.open()

    async def other(_, message):
        bot.seen.append(message.text)

    bot.add_handler(MessageHandler(other, ~filters.regex("^(question|work)")))
    await asyncio.sleep(0)

    yield bot

    # A stuck bot would never stop
    tasks = asyncio.all_tasks() - {asyncio.current_task()}

    for task in tasks:
        task.cancel()

    await asyncio.gather(*tasks, return_exceptions=True)


async def message_ask(bot, message):
    return (await message.ask("Your name?")).text


async def client_ask(bot, message):
    return (await bot.ask(message.chat.id, "Your name?")).text


async def ask_in_a_task(bot, message):
    # What asyncio.wait_for does before Python 3.12
    return (await asyncio.create_task(message.ask("Your name?"))).text


async def start_with_questions(bot, ask, users):
    """Start the bot and have each of *users* send it something that makes it ask them a question"""
    async def on_question(_, message):
        answer = await ask(bot, message)
        bot.seen.append(f"{message.from_user.id} said {answer}")

    bot.add_handler(MessageHandler(on_question, filters.regex("^question")))
    await bot.dispatcher.start()
    await send_questions(bot, users)


async def send_questions(bot, users):
    for user_id in users:
        bot.receive(user_id, "question")

    await asyncio.sleep(0.05)


async def answer_questions(bot, users):
    for user_id in users:
        bot.receive(user_id, f"I am {user_id}")

    await bot.until_seen(*(f"{user_id} said I am {user_id}" for user_id in users))


@pytest.mark.asyncio
@pytest.mark.parametrize("ask", [message_ask, client_ask, ask_in_a_task])
async def test_open_conversations_do_not_stop_the_bot(bot, ask):
    await start_with_questions(bot, ask, USERS)

    # With every worker waiting for an answer nothing else was handled, not even the answers
    bot.receive(99, "someone else")
    await bot.until_seen("someone else")

    await answer_questions(bot, USERS)
    await asyncio.wait_for(bot.dispatcher.stop(), 2)


@pytest.mark.asyncio
async def test_waiting_for_a_button_does_not_stop_the_bot(bot):
    async def ask(bot, message):
        return (await bot.wait_for_callback_query(message.chat.id)).data

    await start_with_questions(bot, ask, [11, 12])

    bot.press_button(11, b"yes")
    await bot.until_seen("11 said yes")


@pytest.mark.asyncio
async def test_waiting_for_an_answer_to_another_client_does_not_stop_the_bot(bot):
    other_client = Bot()

    async def ask(_, message):
        return (await other_client.wait_for_message(message.chat.id)).text

    await start_with_questions(bot, ask, [11, 12])

    bot.receive(99, "someone else")
    await bot.until_seen("someone else")


@pytest.mark.asyncio
async def test_handlers_can_be_added_while_a_conversation_is_open(bot):
    await start_with_questions(bot, message_ask, [11])

    async def late(_, message):
        bot.seen.append(f"late {message.text}")

    # A change waits until no handler runs, and nothing is handled meanwhile: it waited for the conversation to end
    # and kept the bot from getting the answer that would end it
    bot.add_handler(MessageHandler(late), 1)
    await asyncio.sleep(0.02)

    bot.receive(99, "hello")
    await bot.until_seen("late hello")
    await answer_questions(bot, [11])


@pytest.mark.asyncio
async def test_only_the_set_number_of_workers_is_left_after_conversations(bot):
    running, most = 0, 0

    async def on_work(_, message):
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.03)
        running -= 1
        bot.seen.append(message.text)

    bot.add_handler(MessageHandler(on_work, filters.regex("^work")))
    await start_with_questions(bot, message_ask, USERS)
    await answer_questions(bot, USERS)

    for _ in range(2):
        bot.seen.clear()
        await send_questions(bot, USERS)
        await answer_questions(bot, USERS)

    # Workers that stood in for the waiting ones leave after the next update they handle
    for i in range(10):
        bot.receive(99, f"hello {i}")

    await bot.until_seen(*(f"hello {i}" for i in range(10)))

    for i in range(10):
        bot.receive(99, f"work {i}")

    await bot.until_seen(*(f"work {i}" for i in range(10)))
    assert most == WORKERS

    await asyncio.wait_for(bot.dispatcher.stop(), 2)
    # Anything left over for a worker would stop one after the next start
    assert bot.dispatcher.updates_queue.empty()


@pytest.mark.asyncio
@pytest.mark.parametrize("ask", [message_ask, client_ask, ask_in_a_task])
async def test_the_bot_stops_with_open_conversations(bot, ask):
    async def ask_and_clean_up(bot, message):
        try:
            return await ask(bot, message)
        finally:
            await asyncio.sleep(0.02)
            bot.seen.append(f"{message.from_user.id} cleaned up")

    await start_with_questions(bot, ask_and_clean_up, USERS)

    # Nobody was left to get the answers, so stop() waited for them forever
    await asyncio.wait_for(bot.dispatcher.stop(), 1)

    assert sorted(bot.seen) == [f"{user_id} cleaned up" for user_id in USERS]
    assert bot.dispatcher.updates_queue.empty()

    # The client can be started again
    bot.seen.clear()
    await start_with_questions(bot, ask, [11])
    await answer_questions(bot, [11])
    await asyncio.wait_for(bot.dispatcher.stop(), 1)


@pytest.mark.asyncio
async def test_answers_that_came_before_the_stop_are_still_given(bot):
    await start_with_questions(bot, message_ask, [11, 12])

    bot.receive(11, "Ann")
    await asyncio.wait_for(bot.dispatcher.stop(), 1)

    assert bot.seen == ["11 said Ann"]


async def start_with_work(bot, work):
    bot.add_handler(MessageHandler(work, filters.regex("^work")))
    await bot.dispatcher.start()
    bot.receive(11, "work")
    await asyncio.sleep(0.05)


@pytest.mark.asyncio
async def test_stopping_waits_for_handlers_that_do_something(bot):
    async def work(_, message):
        await asyncio.sleep(0.3)
        bot.seen.append("done")

    await start_with_work(bot, work)
    await asyncio.wait_for(bot.dispatcher.stop(), 2)

    assert bot.seen == ["done"]


@pytest.mark.asyncio
async def test_stopping_does_not_wait_forever_for_a_handler(bot, monkeypatch, caplog):
    monkeypatch.setattr(Dispatcher, "STOP_TIMEOUT", 0.2, raising=False)

    async def work(_, message):
        await asyncio.sleep(3600)

    await start_with_work(bot, work)
    await asyncio.wait_for(bot.dispatcher.stop(), 2)

    assert "still running" in caplog.text


@pytest.mark.asyncio
async def test_a_handler_can_stop_the_bot(bot):
    async def work(_, message):
        await bot.dispatcher.stop()
        bot.seen.append("stopped")

    await start_with_work(bot, work)
    # It waited for itself
    await bot.until_seen("stopped")
    await asyncio.sleep(0.05)

    # Its worker left as well: only the fixture's own tasks remain
    assert len(asyncio.all_tasks()) == 1


@pytest.mark.asyncio
async def test_asking_works_after_the_client_was_restarted(bot):
    await bot.dispatcher.start()
    await bot.dispatcher.stop()

    # Plugins are loaded again by the next start, but what gives ask its answers was gone for good
    await start_with_questions(bot, message_ask, [11])
    await answer_questions(bot, [11])
    await bot.dispatcher.stop()
