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

"""Handlers that wait for an answer (ask, listen...) without keeping a worker from handling other updates"""

import asyncio
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional


class Handling:
    """An update being handled by one of a dispatcher's workers"""

    def __init__(self, dispatcher, lock: asyncio.Lock):
        self.dispatcher = dispatcher
        self.worker = asyncio.current_task()
        # Held by the worker while it handles the update: handlers are only added or removed when all locks are free
        self.lock = lock
        self.has_lock = True
        self.has_stand_in = False
        # How many answers are being waited for: a handler can wait for several at once, in tasks of its own
        self.waits = 0
        self.is_done = False

    def start_waiting(self):
        self.waits += 1

        if self.waits > 1:
            return

        self.dispatcher.waiting_workers.add(self.worker)

        # Adding a handler must not have to wait for the conversation to end
        if self.has_lock:
            self.has_lock = False
            self.lock.release()

        self.has_stand_in = self.dispatcher.add_stand_in()

    def stop_waiting(self):
        self.waits -= 1

        # One that a handler left behind may end while its worker handles, and waits for, something else
        if not self.waits and not self.is_done:
            self.dispatcher.waiting_workers.discard(self.worker)
            self.dismiss_stand_in()

    def finish(self):
        self.is_done = True
        self.dispatcher.waiting_workers.discard(self.worker)
        # Tasks the handler left behind may still be waiting, but its worker is free again
        self.dismiss_stand_in()

        if self.has_lock:
            self.has_lock = False
            self.lock.release()

    def dismiss_stand_in(self):
        if self.has_stand_in:
            self.has_stand_in = False
            self.dispatcher.dismiss_stand_in()


# The update the running code is handling, also in the tasks its handler starts
current_handling: ContextVar[Optional[Handling]] = ContextVar("current_handling", default=None)


@contextmanager
def waiting_for_an_answer():
    """Have another worker stand in for the one that runs this code while it waits for an answer.

    The answer is an update as well, so without this a bot with as many open conversations as workers would stop:
    it would handle nothing, not even the answers. Does nothing outside of handlers.
    """
    handling = current_handling.get()

    if handling is None or handling.is_done:
        yield
        return

    handling.start_waiting()

    try:
        yield
    finally:
        handling.stop_waiting()
