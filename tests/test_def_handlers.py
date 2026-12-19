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

"""Handlers that are normal functions (def): they run in a thread, where methods of the client wait for their result"""

import asyncio
import functools
import logging
import threading
import time

import pytest

from pyrogram import ContinuePropagation, StopPropagation, enums, filters, raw
from pyrogram.handler_threads import HandlerThread
from pyrogram.handlers import (
    BotBusinessMessageHandler, CallbackQueryHandler, DisconnectHandler, EditedMessageHandler, ErrorHandler, MessageHandler
)
from . import test_waiting_handlers
from .test_layer_229 import raw_user
from .test_reconnect import Telegram

T = raw.types
F = raw.functions

USER = 11
WORKERS = test_waiting_handlers.WORKERS

bot = test_waiting_handlers.bot


def private_message(text):
    return T.Message(id=1, peer_id=T.PeerUser(user_id=USER), date=1, message=text)


def receive_message(bot):
    bot.receive(USER, "work")


def receive_edit(bot):
    bot.put(T.UpdateEditMessage(message=private_message("work"), pts=1, pts_count=1), USER)


def receive_business_message(bot):
    bot.put(T.UpdateBotNewBusinessMessage(connection_id="b", message=private_message("work"), qts=1), USER)


def press_button(bot):
    bot.press_button(USER, b"work")


@pytest.fixture
def requests(bot):
    """(type, event loop, thread) of each request the bot sends"""
    sent = []
    invoke = bot.invoke

    async def recording_invoke(query, *args, **kwargs):
        sent.append((type(query), asyncio.get_running_loop(), threading.current_thread()))
        # A real request takes a moment
        await asyncio.sleep(0.01)
        return await invoke(query, *args, **kwargs)

    bot.invoke = recording_invoke
    return sent


async def until_asked(bot, count):
    """Wait until this many questions are open: threads can take a moment to start"""
    async def wait():
        while sum(map(len, bot.dispatcher.conversation_handler.waiters.values())) < count:
            await asyncio.sleep(0.005)

    await asyncio.wait_for(wait(), 5)


def typing(client):
    return client.send_chat_action(USER, enums.ChatAction.TYPING)


@pytest.mark.asyncio
@pytest.mark.parametrize("handler, receive", [
    (MessageHandler, receive_message),
    (BotBusinessMessageHandler, receive_business_message),
    (CallbackQueryHandler, press_button),
    (EditedMessageHandler, receive_edit),
], ids=["message", "business-message", "button", "edited-message"])
async def test_normal_functions_can_handle_updates(bot, requests, caplog, handler, receive):
    threads = []

    def handle(client, update):
        threads.append(threading.current_thread())
        # Was a coroutine that nothing awaited: nothing was sent, and the handler went on as if it had been
        bot.seen.append(("result", typing(client)))

    bot.add_handler(handler(handle), -1)
    await bot.dispatcher.start()
    receive(bot)
    await bot.until_seen(("result", True))
    await asyncio.sleep(0.02)

    # A function that blocks must not stop everything else
    assert threads[0] is not threading.main_thread()
    # The connection belongs to the client's event loop and can't be used from another one
    assert (F.messages.SetTyping, asyncio.get_running_loop(), threading.main_thread()) in requests
    assert "Unhandled exception" not in caplog.text


@pytest.mark.asyncio
async def test_bound_methods_and_generators_work_in_normal_functions(bot, requests):
    bot.responses = [True, T.messages.Messages(messages=[private_message("old")], topics=[], chats=[],
                                              users=[raw_user(USER)])]

    def handle(client, message):
        done = message.reply_chat_action(enums.ChatAction.TYPING)
        bot.seen.append((done, *[old.text for old in client.get_chat_history(USER, limit=1)]))

    bot.add_handler(MessageHandler(handle, filters.regex("^work")), -1)
    await bot.dispatcher.start()
    bot.receive(USER, "work")

    await bot.until_seen((True, "old"))
    assert {loop for _, loop, _ in requests} == {asyncio.get_running_loop()}


@pytest.mark.asyncio
async def test_a_blocking_function_does_not_stop_the_bot(bot):
    release = threading.Event()

    def handle(_, message):
        release.wait(5)
        bot.seen.append("released")

    bot.add_handler(MessageHandler(handle, filters.regex("^work")))
    await bot.dispatcher.start()

    try:
        bot.receive(USER, "work")
        bot.receive(USER, "hello")
        await bot.until_seen("hello")
        assert "released" not in bot.seen
    finally:
        release.set()

    await bot.until_seen("released")


@pytest.mark.asyncio
@pytest.mark.parametrize("error, reached", [
    (None, ["first", "other group"]), (StopPropagation, ["first"]), (ContinuePropagation, ["first", "second", "other group"])
], ids=["nothing", "stop", "continue"])
async def test_normal_functions_control_the_propagation(bot, error, reached):
    def first(_, message):
        bot.seen.append("first")

        if error:
            raise error

    bot.add_handler(MessageHandler(first), -2)
    bot.add_handler(MessageHandler(lambda *_: bot.seen.append("second")), -2)
    bot.add_handler(MessageHandler(lambda *_: bot.seen.append("other group")), -1)
    await bot.dispatcher.start()
    bot.receive(USER, "work")
    await asyncio.sleep(0.1)

    assert bot.seen == reached


@pytest.mark.asyncio
async def test_functions_that_return_a_coroutine_are_awaited(bot):
    async def handle(_, message):
        await asyncio.sleep(0)
        bot.seen.append("handled")

    # E.g. a decorator that checks something first
    @functools.wraps(handle)
    def wrapper(client, message):
        return handle(client, message)

    class Callable:
        async def __call__(self, _, message):
            bot.seen.append("object")

    bot.add_handler(MessageHandler(wrapper), -2)
    bot.add_handler(MessageHandler(Callable()), -1)
    await bot.dispatcher.start()
    bot.receive(USER, "work")

    await bot.until_seen("handled", "object")


@pytest.mark.asyncio
async def test_normal_functions_can_handle_errors(bot, requests, caplog):
    async def fail(*_):
        raise RuntimeError("failed")

    def on_error(client, update, error):
        bot.seen.append((str(error), typing(client)))

    bot.add_handler(MessageHandler(fail), -1)
    bot.add_handler(ErrorHandler(on_error))
    await bot.dispatcher.start()
    bot.receive(USER, "work")

    await bot.until_seen(("failed", True))
    await asyncio.sleep(0.02)
    assert "Error in error handler" not in caplog.text


@pytest.mark.asyncio
async def test_normal_functions_can_be_the_next_step(bot, requests):
    def next_step(client, message):
        bot.seen.append((message.text, typing(client)))

    bot.register_next_step_handler(next_step, chat_id=USER)
    await bot.dispatcher.start()
    bot.receive(USER, "answer")

    await bot.until_seen(("answer", True))


@pytest.mark.asyncio
async def test_normal_functions_can_ask(bot):
    def ask(client, message):
        bot.seen.append(f"{message.from_user.id} said {message.ask('Your name?').text}")

    # A filter that is a normal function needs a thread too
    bot.add_handler(MessageHandler(ask, filters.create(lambda _, __, message: message.text == "question")))
    await bot.dispatcher.start()
    users = range(20, 20 + 3 * WORKERS)

    # More than there are workers: the answers have to be handled as well
    for user_id in users:
        bot.receive(user_id, "question")

    await until_asked(bot, len(users))

    for user_id in users:
        bot.receive(user_id, "me")

    await bot.until_seen(*(f"{user_id} said me" for user_id in users))


@pytest.mark.asyncio
async def test_a_normal_function_can_stop_the_bot(bot):
    def stop(client, message):
        asyncio.run_coroutine_threadsafe(client.dispatcher.stop(), client.loop).result(5)
        bot.seen.append("stopped")

    bot.add_handler(MessageHandler(stop, filters.regex("^work")))
    await bot.dispatcher.start()
    bot.receive(USER, "work")

    await bot.until_seen("stopped")


@pytest.mark.asyncio
async def test_stopping_ends_normal_functions_that_wait_for_an_answer(bot):
    def ask(client, message):
        try:
            message.ask("Your name?")
        except asyncio.CancelledError:
            bot.seen.append("cancelled")

            try:
                typing(client)
            except asyncio.CancelledError:
                bot.seen.append("cancelled again")

    bot.add_handler(MessageHandler(ask, filters.regex("^question")))
    await bot.dispatcher.start()
    bot.receive(USER, "question")
    await until_asked(bot, 1)

    # The thread would wait forever, and keep the program from ending
    await asyncio.wait_for(bot.dispatcher.stop(), 5)
    await bot.until_seen("cancelled", "cancelled again")


@pytest.mark.asyncio
async def test_a_cancelled_function_can_not_start_anything():
    thread = HandlerThread(asyncio.get_running_loop())
    started = []

    async def request():
        started.append(True)

    def go_on():
        for _ in range(200):
            with pytest.raises(asyncio.CancelledError):
                thread.wait_for(request())

    thread.cancel()
    await asyncio.to_thread(go_on)

    # A request that only takes a moment was over before it could be cancelled
    assert started == []


@pytest.mark.asyncio
async def test_a_function_cancelled_while_it_starts_a_request_does_not_hang(monkeypatch):
    thread = HandlerThread(asyncio.get_running_loop())
    start = asyncio.run_coroutine_threadsafe

    def start_and_get_cancelled(coroutine, loop):
        future = start(coroutine, loop)
        # The thread hasn't got the future yet, so there is nothing to cancel
        thread.cancel()
        return future

    monkeypatch.setattr(asyncio, "run_coroutine_threadsafe", start_and_get_cancelled)

    def wait():
        with pytest.raises(asyncio.CancelledError):
            thread.wait_for(asyncio.sleep(1.5))

    started_at = time.monotonic()
    await asyncio.to_thread(wait)
    assert time.monotonic() - started_at < 1


@pytest.mark.asyncio
async def test_normal_functions_can_handle_disconnections(caplog):
    telegram = Telegram()
    threads = []
    telegram.client.disconnect_handler = DisconnectHandler(
        lambda client: threads.append(threading.current_thread())
    ).callback
    telegram.client.handler_executor = None
    session = telegram.session()
    await session.start()

    with caplog.at_level(logging.ERROR):
        await session.stop()

    assert len(threads) == 1 and threads[0] is not threading.main_thread()
    # TypeError: 'NoneType' object can't be awaited
    assert caplog.text == ""
