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

"""Building blocks of uploads and downloads over several connections.

- :class:`AdaptiveRateLimiter` paces the parts of a client's transfers, slows down after a flood wait and speeds back
  up while parts go through.
- :class:`PartSender` sends the parts of one transfer: flood waits are waited out part by part instead of failing the
  whole transfer, and a transfer that makes no progress for :data:`STALL_TIMEOUT` seconds is ended.
- :class:`ReadAheadBudget` bounds the memory held by chunks downloaded ahead of the one a reader needs next.
- :class:`WorkerPool` runs the parts of one transfer over a pool of connections, a few at a time on each, and
  :class:`ParallelDownload` fetches the chunks of one file with it.
"""

import asyncio
import logging
import math
import time
from collections import deque
from typing import Awaitable, Callable, Optional

from pyrogram import raw
from pyrogram.errors import FloodWait, FloodPremiumWait

log = logging.getLogger(__name__)

# How many times one part is sent again after a flood wait, before the transfer fails
MAX_PART_RETRIES = 16
# Longer flood waits fail the transfer at once: waiting them out would look like a hang
MAX_FLOOD_WAIT = 300
# A transfer during which no part went through for this many seconds is ended
STALL_TIMEOUT = 15 * 60


class AdaptiveRateLimiter:
    """Pace requests to at most *rate* per second, slowing down after a flood wait and speeding back up on success.

    Every flood wait also pauses all requests paced by the limiter until it is over: the other parts in flight would
    only run into the same wait.

    Parameters:
        rate (``float``, *optional*):
            Requests per second, and the most it speeds back up to. None for no limit; flood waits still pause the
            requests.

        min_rate (``float``, *optional*):
            The slowest it gets after repeated flood waits.
    """

    clock = staticmethod(time.monotonic)
    sleep = staticmethod(asyncio.sleep)

    # The rate is halved after a flood wait and grows back by this share of the maximum for every request that went
    # through: from half speed back to full speed in 25 requests
    SLOWDOWN = 0.5
    SPEEDUP = 0.02

    def __init__(self, rate: Optional[float] = None, min_rate: float = 1.0):
        self.max_rate = rate
        self.rate = rate
        self.min_rate = min_rate
        self.next_slot = 0.0
        self.resume_at = 0.0
        self.last_slowdown = None

    def set_max_rate(self, rate: Optional[float]):
        """Change the most requests per second, e.g. when the account becomes premium."""
        if rate == self.max_rate:
            return

        self.max_rate = rate
        self.rate = rate if rate is None or self.rate is None else min(self.rate, rate)

    async def acquire(self):
        """Wait for the next request's turn."""
        while True:
            now = self.clock()

            if self.resume_at > now:
                await self.sleep(self.resume_at - now)
                continue

            if self.rate is None:
                return

            # The slot is taken before sleeping, so requests waiting at the same time get consecutive slots
            slot = max(now, self.next_slot)
            self.next_slot = slot + 1 / self.rate

            if slot > now:
                await self.sleep(slot - now)

            return

    def flood(self, seconds: float):
        """A request got a flood wait of *seconds*: pause every request until it is over, and slow down."""
        now = self.clock()

        # The parts in flight with it get the same flood wait: slow down once for all of them
        if self.rate is not None and (self.last_slowdown is None or now - self.last_slowdown >= max(seconds, 1)):
            self.rate = max(self.min_rate, self.rate * self.SLOWDOWN)
            self.last_slowdown = now
            log.info("Slowed transfers down to %.1f requests per second after a flood wait", self.rate)

        self.resume_at = max(self.resume_at, now + seconds)
        self.next_slot = max(self.next_slot, self.resume_at)

    def success(self):
        """A request went through: speed back up."""
        if self.rate is not None and self.rate < self.max_rate:
            self.rate = min(self.max_rate, self.rate + self.max_rate * self.SPEEDUP)


class PartSender:
    """Send the parts (requests) of one transfer through a rate limiter.

    A flood wait of a part is waited out and the part sent again, up to :data:`MAX_PART_RETRIES` times; waits longer
    than :data:`MAX_FLOOD_WAIT` seconds are raised. The client's *sleep_threshold* (10 seconds by default) used to fail
    the whole transfer at the first longer flood wait. When no part has gone through for :data:`STALL_TIMEOUT`
    seconds, waiting is given up and TimeoutError raised. Other errors are left to the session, which sends the request
    again after network errors.
    """

    def __init__(self, limiter: AdaptiveRateLimiter, what: str = "transfer"):
        self.limiter = limiter
        self.what = what
        self.last_progress = limiter.clock()

    async def __call__(self, session, query):
        retries = 0

        while True:
            await self.limiter.acquire()

            try:
                # Flood waits come back here, however short: the limiter waits them out for every part at once
                result = await session.invoke(query, sleep_threshold=0)
            except (FloodWait, FloodPremiumWait) as e:
                wait = int(e.value or 0)

                if wait > MAX_FLOOD_WAIT or retries >= MAX_PART_RETRIES:
                    raise

                if self.limiter.clock() + wait - self.last_progress > STALL_TIMEOUT:
                    raise TimeoutError(
                        f"The {self.what} stalled: nothing went through for {STALL_TIMEOUT // 60} minutes"
                    ) from e

                retries += 1
                log.info('Waiting %s seconds before sending "%s" again (retry %s of %s)',
                         wait, type(query).__name__, retries, MAX_PART_RETRIES)
                self.limiter.flood(wait)
                continue

            self.limiter.success()
            self.last_progress = self.limiter.clock()

            return result


class ReadAheadBudget:
    """A number of bytes shared by downloads, taken before a chunk is fetched and given back once it was read.

    Waiters are served first come, first served. The asyncio objects are made when needed, in the running event loop,
    so a client can be used from one loop after another.
    """

    def __init__(self, size: int):
        self.size = size
        self.available = size
        self.waiters = deque()

    async def acquire(self, amount: int):
        if not self.waiters and self.available >= amount:
            self.available -= amount
            return

        future = asyncio.get_running_loop().create_future()
        self.waiters.append((amount, future))

        try:
            await future
        except asyncio.CancelledError:
            if future.done() and not future.cancelled():
                # Granted just as the waiter was cancelled
                self.release(amount)
            else:
                self.waiters.remove((amount, future))
                self._wake()

            raise

    def release(self, amount: int):
        self.available += amount
        self._wake()

    def _wake(self):
        while self.waiters and self.available >= self.waiters[0][0]:
            amount, future = self.waiters.popleft()

            if future.done():
                continue

            self.available -= amount
            future.set_result(None)


class WorkerPool:
    """Run ``job(session, index)`` once for every index from *start* to *end* (excluded), over several connections.

    *workers* workers on each of up to *connections* connections take the indexes in order. The first error (a failed
    job, or the first connection failing to open) fails the pool: the other jobs are cancelled, not waited for, and
    :meth:`run` raises it. Other connections that fail to open only leave fewer workers.

    Parameters:
        open_connection (``Callable``):
            ``open_connection(n)`` returns the session of connection *n*, the first being 0.

        job (``Callable``, *optional*):
            ``await job(session, index)``. Subclasses override :meth:`job` instead.
    """

    def __init__(
        self,
        open_connection: Callable[[int], Awaitable],
        connections: int,
        workers: int,
        start: int,
        end: int,
        job: Optional[Callable[..., Awaitable]] = None
    ):
        self.open_connection = open_connection
        self.workers = workers
        self.start = start
        self.end = end

        if job is not None:
            self.job = job

        # More connections than the indexes can keep busy would only be opened for nothing
        self.connections = max(1, min(connections, math.ceil((end - start) / workers)))
        self.next_index = start
        self.done = 0
        self.error: Optional[BaseException] = None
        self.tasks = []
        self.changed = asyncio.Event()

    async def job(self, session, index: int):
        raise NotImplementedError

    async def before_take(self) -> bool:
        """Called by a worker before it takes the next index; returning False stops the worker."""
        return True

    def fail(self, error: BaseException):
        if self.error is None:
            self.error = error

            # Jobs still running would only be thrown away: flood waits they wait out could take minutes
            for task in self.tasks:
                task.cancel()

        self.changed.set()

    async def run(self):
        """Run every job, raising the first error."""
        self.tasks = [asyncio.create_task(self._connection(i)) for i in range(self.connections)]

        try:
            # Tasks cancelled by fail() don't end the wait early, and the error is raised below
            await asyncio.gather(*self.tasks, return_exceptions=True)
        finally:
            for task in self.tasks:
                task.cancel()

            await asyncio.gather(*self.tasks, return_exceptions=True)

        if self.error is not None:
            raise self.error

        if self.done != self.end - self.start:
            raise RuntimeError(f"Only {self.done} of {self.end - self.start} parts were transferred")

    async def _connection(self, connection: int):
        try:
            session = await self.open_connection(connection)
        except Exception as e:
            if connection == 0:
                self.fail(e)
            else:
                log.warning("Transferring over fewer connections, connection %s failed to open: %r", connection, e)

            return

        await asyncio.gather(*(self._worker(session) for _ in range(self.workers)))

    async def _worker(self, session):
        while self.error is None and self.next_index < self.end:
            if not await self.before_take():
                return

            index = self.next_index
            self.next_index += 1

            try:
                await self.job(session, index)
                self.done += 1
            except asyncio.CancelledError:
                raise
            except BaseException as e:
                self.fail(e)
                return


class ParallelDownload(WorkerPool):
    """Fetch chunks *start* to *end* (excluded) of a file whose size is known, over several connections at once.

    Each chunk goes to ``deliver(index, data)`` as it arrives, in any order; :meth:`ordered` yields them in order
    instead. Every chunk must have exactly the size the file's size says it has: a short (or long) chunk, a failed
    request or an answer that is not a chunk fails the whole download, so a file with holes is never taken for a
    complete one.

    With a *budget* every chunk takes its size from it before it is fetched and gives it back once :meth:`ordered` has
    yielded it, which bounds the chunks waiting for an earlier one. Chunks are taken in order after their budget, so
    the chunk the reader needs next always has its budget and the download can't deadlock.
    """

    def __init__(
        self,
        open_connection: Callable[[int], Awaitable],
        connections: int,
        workers: int,
        location,
        file_size: int,
        start: int,
        end: int,
        chunk_size: int,
        sender: Callable,
        deliver: Optional[Callable[[int, bytes], Awaitable]] = None,
        budget: Optional[ReadAheadBudget] = None
    ):
        super().__init__(open_connection, connections, workers, start, end)

        self.location = location
        self.file_size = file_size
        self.chunk_size = chunk_size
        self.sender = sender
        self.deliver = deliver or self._keep
        self.budget = budget
        self.held = 0
        self.ready = {}
        self.task = None

    def expected_size(self, index: int) -> int:
        return min(self.chunk_size, self.file_size - index * self.chunk_size)

    async def _keep(self, index: int, data: bytes):
        self.ready[index] = data
        self.changed.set()

    async def before_take(self) -> bool:
        if self.budget is None:
            return True

        await self.budget.acquire(self.chunk_size)
        self.held += self.chunk_size

        if self.error is not None or self.next_index >= self.end:
            self._release(self.chunk_size)
            return False

        return True

    async def job(self, session, index: int):
        offset = index * self.chunk_size
        r = await self.sender(
            session,
            raw.functions.upload.GetFile(location=self.location, offset=offset, limit=self.chunk_size)
        )

        if not isinstance(r, raw.types.upload.File):
            raise ValueError(f"Expected a chunk of the file at offset {offset}, got {type(r).__name__}")

        expected = self.expected_size(index)

        if len(r.bytes) != expected:
            raise ValueError(
                f"Telegram sent {len(r.bytes)} bytes at offset {offset} instead of {expected}: the download is incomplete"
            )

        await self.deliver(index, r.bytes)

    def _release(self, amount: int):
        self.held -= amount
        self.budget.release(amount)

    def begin(self):
        """Start fetching chunks in the background, e.g. while the reader still has the first one."""
        if self.task is None:
            self.task = asyncio.create_task(self.run())

    async def close(self):
        """Stop the requests still running and give back the budget of chunks fetched but never yielded."""
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

        # Otherwise the other downloads would have less of the shared budget from now on
        if self.budget is not None and self.held:
            self._release(self.held)

        self.ready.clear()

    async def ordered(self):
        """Run the download and yield its chunks in order."""
        self.begin()

        try:
            for index in range(self.start, self.end):
                while index not in self.ready:
                    if self.error is not None:
                        raise self.error

                    if self.task.done():
                        # Raises what run() raised; nothing else ends it before every chunk is ready
                        self.task.result()
                        raise RuntimeError(f"Chunk {index} was not downloaded")

                    self.changed.clear()
                    await self.changed.wait()

                data = self.ready.pop(index)

                if self.budget is not None:
                    self._release(self.chunk_size)

                yield data

            await self.task
        finally:
            await self.close()
