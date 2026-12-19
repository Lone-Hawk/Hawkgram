#  Hawkgram - Telegram MTProto API Client Library for Python
#  Copyright (C) 2017-present Dan <https://github.com/delivrance>
#  Copyright (C) 2022-present Mayuri-Chan <https://github.com/Mayuri-Chan>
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

"""Handlers that are normal functions (def) instead of async ones: they run in a thread, so that they can block"""

import asyncio
import concurrent.futures
import functools
import inspect
from contextvars import ContextVar, copy_context
from typing import Any, AsyncGenerator, Callable, Coroutine, Iterator, Optional

import pyrogram


class HandlerThread:
    """A handler running in a thread. What it calls runs on the client's event loop, while the thread waits for it"""

    def __init__(self, loop: asyncio.AbstractEventLoop):
        self.loop = loop
        self.future = None
        self.is_cancelled = False

    def wait_for(self, coroutine: Coroutine) -> Any:
        if self.is_cancelled:
            coroutine.close()
            raise asyncio.CancelledError

        self.future = asyncio.run_coroutine_threadsafe(coroutine, self.loop)

        # cancel() can come at any moment: it sets this before it looks at the future
        if self.is_cancelled:
            self.future.cancel()

        try:
            return self.future.result()
        except concurrent.futures.CancelledError:
            # What an async handler gets
            raise asyncio.CancelledError from None

    def iterate(self, generator: AsyncGenerator) -> Iterator:
        async def get_next():
            try:
                return await generator.__anext__(), False
            except StopAsyncIteration:
                return None, True

        while True:
            item, is_done = self.wait_for(get_next())

            if is_done:
                return

            yield item

    def cancel(self):
        """End what the handler waits for, and everything it tries after that: a thread itself can't be ended"""
        self.is_cancelled = True

        if self.future is not None:
            self.future.cancel()


# Also set in what a handler calls, which runs on the event loop: use current_handler_thread()
_handler_thread: ContextVar[Optional[HandlerThread]] = ContextVar("handler_thread", default=None)


def current_handler_thread() -> Optional[HandlerThread]:
    """The thread of the handler that runs this code, None anywhere else"""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return _handler_thread.get()

    return None


async def call_handler(client: "pyrogram.Client", callback: Callable, *args: Any):
    """Call a function given by the user. All kinds of handlers have to use this, so that normal functions work"""
    if inspect.iscoroutinefunction(callback):
        await callback(client, *args)
        return

    loop = asyncio.get_running_loop()
    thread = HandlerThread(loop)
    # The context also says which update is being handled (see pyrogram.waiting)
    context = copy_context()
    context.run(_handler_thread.set, thread)

    try:
        result = await loop.run_in_executor(
            client.handler_executor, functools.partial(context.run, callback, client, *args)
        )
    except asyncio.CancelledError:
        thread.cancel()
        raise

    # E.g. an async handler in a decorator that is a normal function
    if inspect.isawaitable(result):
        await result
