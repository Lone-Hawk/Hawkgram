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

import asyncio
import bisect
import logging
import os
import time
from hashlib import sha1
from io import BytesIO
from typing import Optional

import pyrogram
from pyrogram import raw
from pyrogram.connection import Connection
from pyrogram.crypto import mtproto
from pyrogram.errors import (
    RPCError, InternalServerError, AuthKeyDuplicated,
    FloodWait, FloodPremiumWait,
    ServiceUnavailable, BadMsgNotification, RandomIdDuplicate,
    SecurityCheckMismatch, Unauthorized
)
from pyrogram.handler_threads import call_handler
from pyrogram.raw.all import layer
from pyrogram.raw.core import TLObject, MsgContainer, Int, FutureSalts, UnknownObject
from .internals import MsgId, MsgFactory, Sequencer

log = logging.getLogger(__name__)


class Result:
    def __init__(self):
        self.value = None
        self.event = asyncio.Event()
        # The connection the request was sent over, None until then
        self.connection = None


class Session:
    START_TIMEOUT = 2
    WAIT_TIMEOUT = 15
    SLEEP_THRESHOLD = 10
    MAX_RETRIES = 10
    ACKS_THRESHOLD = 10
    PING_INTERVAL = 5
    # Seconds to wait before connecting again double with each attempt, up to this many
    MAX_RETRY_DELAY = 15
    # The same for requests that Telegram's servers fail to answer. Shorter, because someone waits for the answer
    MAX_SERVER_ERROR_DELAY = 4
    STORED_MSG_IDS_MAX_SIZE = 500

    TRANSPORT_ERRORS = {
        404: "auth key not found",
        429: "transport flood",
        444: "invalid DC"
    }

    # Requests that move money and that Telegram can't recognize when they arrive again (they have no random_id).
    # After a timeout, a lost connection or an internal server error they may have been carried out anyway, so they are
    # never sent again automatically: a payment used to be sent up to 11 times when its answer didn't come in time.
    NOT_RESENT = (
        raw.functions.payments.SendStarsForm,
        raw.functions.payments.SendPaymentForm,
        raw.functions.payments.FulfillStarsSubscription,
        raw.functions.payments.RefundStarsCharge,
    )

    def __init__(
        self,
        client: "pyrogram.Client",
        dc_id: int,
        auth_key: bytes,
        test_mode: bool,
        is_media: bool = False,
        is_cdn: bool = False
    ):
        self.client = client
        self.dc_id = dc_id
        self.auth_key = auth_key
        self.test_mode = test_mode
        self.is_media = is_media
        self.is_cdn = is_cdn

        self.connection: Optional[Connection] = None

        self.auth_key_id = sha1(auth_key).digest()[-8:]

        self.session_id = os.urandom(8)
        self.msg_factory = MsgFactory()

        self.salt = 0

        self.pending_acks = set()

        self.results = {}

        # The msg_ids received last, in order, and the highest one dropped from them. Kept for the session's lifetime:
        # after reconnecting, Telegram sends messages again that weren't acknowledged
        self.stored_msg_ids = []
        self.dropped_msg_id = 0

        self.ping_task = None
        self.ping_task_event = asyncio.Event()

        self.recv_task = None

        # Messages are encrypted and packets decrypted in the shared crypto pool. Its one thread happens to return them
        # in order, but pyrogram.crypto_executor can be replaced by a bigger pool; these keep sending and processing
        # them in order whatever the pool (see Sequencer). New ones for each connection.
        self.send_order = Sequencer()
        self.packet_order = Sequencer()

        self.is_started = asyncio.Event()
        # Set by stop(): a lost connection is then not replaced any more
        self.is_stopped = False
        self.restart_task = None
        self.lost_requests_task = None

        # A suspended session has no connection until the next request
        self.is_suspended = False
        self.suspend_task = None
        self.last_used = time.monotonic()

        self.loop = asyncio.get_event_loop()

    async def start(self):
        """Connect, trying again for as long as Telegram can't be reached. Raises if Telegram refuses the client."""
        self.is_stopped = False
        await self._start()

    async def _start(self, is_restart: bool = False):
        attempt = 0

        while True:
            attempt += 1
            delay = min(2 ** (attempt - 1), self.MAX_RETRY_DELAY)

            self.connection = self.client.connection_factory(
                dc_id=self.dc_id,
                test_mode=self.test_mode,
                ipv6=self.client.ipv6,
                alt_port=self.client.alt_port,
                proxy=self.client.proxy,
                media=self.is_media,
                protocol_factory=self.client.protocol_factory
            )
            self.send_order = Sequencer()
            self.packet_order = Sequencer()

            try:
                await self.connection.connect()

                self.recv_task = self.loop.create_task(self.recv_worker())

                await self.send(raw.functions.Ping(ping_id=0), timeout=self.START_TIMEOUT)

                if not self.is_cdn:
                    await self.send(
                        raw.functions.InvokeWithLayer(
                            layer=layer,
                            query=raw.functions.InitConnection(
                                api_id=await self.client.storage.api_id(),
                                app_version=self.client.app_version,
                                device_model=self.client.device_model,
                                system_version=self.client.system_version,
                                system_lang_code=self.client.system_lang_code,
                                lang_code=self.client.lang_code,
                                lang_pack=self.client.lang_pack,
                                query=raw.functions.help.GetConfig(),
                            )
                        ),
                        timeout=self.START_TIMEOUT
                    )

                # Lost right after the last answer: recv_worker leaves reconnecting to this method until the session is
                # started. Only the next ping noticed it, while requests used up their retries on the dead connection
                if self.recv_task.done():
                    raise ConnectionError("The connection was lost while the session was starting")

                self.ping_task = self.loop.create_task(self.ping_worker())

                log.info("Session initialized: Layer %s", layer)
                log.info("Device: %s - %s", self.client.device_model, self.client.app_version)
                log.info("System: %s (%s)", self.client.system_version, self.client.lang_code)
            except (FloodWait, FloodPremiumWait) as e:
                await self._stop()
                delay = e.value
                error = e
            except (OSError, InternalServerError, ServiceUnavailable) as e:
                await self._stop()
                error = e
            except RPCError as e:
                await self._stop()

                # Telegram refuses the client (e.g. a wrong api_id): asking again doesn't change that. A client that was
                # accepted before goes on trying, as nobody would see the error, unless its login is gone
                if not is_restart or isinstance(e, (AuthKeyDuplicated, Unauthorized)):
                    raise

                error = e
            except Exception as e:
                await self._stop()
                raise e
            else:
                break

            # Connecting again at once, forever, kept the CPU and the network busy and could get the client limited
            (log.warning if attempt >= 3 else log.info)(
                "[%s] Connecting failed, trying again in %s seconds: %s",
                self.client.name, delay, str(error) or repr(error)
            )
            await asyncio.sleep(delay)

        self.is_started.set()

        log.info("Session started")

    def is_idle(self, seconds: float) -> bool:
        """Whether the session is connected, but hasn't been used for this long"""
        return (
            self.is_started.is_set()
            and not self.is_stopped
            and not self.results
            and time.monotonic() - self.last_used >= seconds
        )

    async def suspend(self):
        """Close the connection until the next request, which opens it again (see resume).

        The session stays usable for whoever holds it, e.g. a download that is read slowly, and keeps its login.
        """
        self.is_suspended = True
        self.is_stopped = True
        self.suspend_task = self.loop.create_task(self._stop())

        await asyncio.wait([self.suspend_task])
        # Raises the error that kept it from closing, if any
        self.suspend_task.result()

    def resume(self):
        self.is_suspended = False
        self.is_stopped = False
        self.start_restart()

    async def stop(self):
        self.is_suspended = False
        self.is_stopped = True

        # Reconnecting would leave a new connection open behind a stopped session. (The disconnect handler runs while
        # reconnecting, and may be what stops the client: the task can't wait for itself.)
        if self.restart_task is not None and self.restart_task is not asyncio.current_task():
            self.restart_task.cancel()
            await asyncio.wait([self.restart_task])

        if self.lost_requests_task is not None:
            self.lost_requests_task.cancel()

        await self._stop()

    async def _stop(self):
        self.is_started.clear()

        self.ping_task_event.set()

        # Unlike awaiting the tasks, this doesn't cancel them when the restart doing it is cancelled
        if self.ping_task is not None:
            await asyncio.wait([self.ping_task])

        self.ping_task_event.clear()

        await self.connection.close()

        error = None

        if self.recv_task:
            await asyncio.wait([self.recv_task])
            # E.g. for a login that doesn't exist any more. Taken once: the disconnect handler may stop the client
            error = self.recv_task.exception()
            self.recv_task = None

        if not self.is_media and callable(self.client.disconnect_handler):
            try:
                await call_handler(self.client, self.client.disconnect_handler)
            except Exception as e:
                log.exception(e)

        log.info("Session stopped")

        if error is not None:
            # Whoever stops the session doesn't need its login any more, and has more to close
            if not self.is_stopped:
                raise error

            log.warning("[%s] The connection ended with an error: %s", self.client.name, error)

    async def restart(self):
        """Replace the connection. Does nothing once the session is stopped"""
        task = self.start_restart()

        if task is not None:
            await asyncio.shield(task)

    def start_restart(self) -> Optional[asyncio.Task]:
        """Replace the connection in the background, unless that is already being done.

        A lost connection is noticed in several places, e.g. when receiving and when sending a ping. Each of them
        used to reconnect, which left connections open that nothing used or closed.
        """
        if self.is_stopped:
            return None

        if self.restart_task is None or self.restart_task.done():
            self.restart_task = self.loop.create_task(self._restart())
            # Logged by _restart: asyncio doesn't need to report it once more when nobody waits for the task
            self.restart_task.add_done_callback(lambda task: task.cancelled() or task.exception())

        return self.restart_task

    async def _restart(self):
        try:
            # A request can come while the connection is still being closed
            if self.suspend_task is not None:
                await asyncio.wait([self.suspend_task])

            await self._stop()

            # The disconnect handler may have stopped the client
            if not self.is_stopped:
                await self._start(is_restart=True)
                # In a task of its own: the connection may be lost again before the answer comes
                self.lost_requests_task = self.loop.create_task(self.resend_lost_requests())
        except Exception as e:
            log.error("[%s] Unable to reconnect: %s", self.client.name, str(e) or repr(e))
            raise

    async def resend_lost_requests(self):
        """Have the requests sent again that were lost with the last connection.

        They used to wait for an answer until their timeout. Telegram is asked which ones it never received: the others
        may have been carried out, and it sends their answers again by itself.
        https://core.telegram.org/mtproto/service_messages_about_messages#request-for-message-status-information
        """
        msg_ids = [
            msg_id for msg_id, result in self.results.items()
            if result.value is None and result.connection not in (None, self.connection)
        ]

        if not msg_ids:
            return

        try:
            answer = await self.send(raw.types.MsgsStateReq(msg_ids=msg_ids))
        except (OSError, RPCError, BadMsgNotification) as e:
            log.info("[%s] Unable to ask which requests were lost: %s", self.client.name, str(e) or repr(e))
            return

        if not isinstance(answer, raw.types.MsgsStateInfo):
            return

        for msg_id, state in zip(msg_ids, answer.info):
            result = self.results.get(msg_id)

            # The lowest three bits: 2 and 3 mean that it was certainly not received
            if state & 7 in (2, 3) and result is not None and result.value is None:
                result.value = ConnectionError("The connection was lost before the request arrived")
                result.event.set()

    async def handle_packet(self, packet):
        # recv_worker starts a task for each packet, and tasks start in the order they were created: the turn is taken
        # in the order the packets arrived. They are decrypted concurrently, but processed in that order.
        turn = self.packet_order.take()

        try:
            await self.process_packet(packet, turn)
        finally:
            turn.done()

    async def process_packet(self, packet, turn):
        try:
            data = await self.loop.run_in_executor(
                pyrogram.crypto_executor,
                mtproto.unpack,
                BytesIO(packet),
                self.session_id,
                self.auth_key,
                self.auth_key_id
            )
        except SecurityCheckMismatch as e:
            # The packet failed an integrity or consistency check: discard it without trusting any of its content
            log.warning("Discarding packet that failed a security check: %s", e)
            return
        except ValueError as e:
            log.debug(e)
            self.start_restart()
            return

        # The msg_id checks below compare each message with the ones before it, and updates are passed on in order
        await turn.wait()

        messages = (
            data.body.messages
            if isinstance(data.body, MsgContainer)
            else [data]
        )

        # Only the types are logged: contents include private messages, login codes and other secrets
        log.debug("Received: %s", ", ".join(type(m.body).__name__ for m in messages))

        # With a local clock that is off, the server's msg_ids fall outside the time window checked below, so nothing
        # would work. The server's time is taken, before that check, from an answer to a request that is waiting for
        # it: a replayed old message can't refer to one. Either the server rejected our msg_id
        # (bad_msg_notification 16: too low, 17: too high), or it accepted it and its answer is out of our window: a
        # clock 31 to 300 seconds slow gets no notification (the server accepts msg_ids up to 300 seconds old), and
        # every answer used to be dropped, with the connection, forever.
        # https://core.telegram.org/mtproto/service_messages_about_messages#notice-of-ignored-error-message
        for msg in messages:
            if Session.answered_msg_id(msg.body) not in self.results:
                continue

            if (
                (isinstance(msg.body, raw.types.BadMsgNotification) and msg.body.error_code in (16, 17))
                or not MsgId.is_in_time_window(msg.msg_id)
            ):
                MsgId.set_server_time(msg.msg_id)

        for msg in messages:
            if msg.seq_no % 2 != 0:
                if msg.msg_id in self.pending_acks:
                    continue
                else:
                    self.pending_acks.add(msg.msg_id)

            if len(self.stored_msg_ids) > Session.STORED_MSG_IDS_MAX_SIZE:
                count = Session.STORED_MSG_IDS_MAX_SIZE // 2
                self.dropped_msg_id = self.stored_msg_ids[count - 1]
                del self.stored_msg_ids[:count]

            # A message received before, or one too old to tell, must not be handled (again). It isn't a reason to close
            # the connection, as was done before: Telegram sends messages again until it gets their acknowledgement.
            # Its msg_id is in pending_acks by now, so this one is acknowledged too
            index = bisect.bisect_left(self.stored_msg_ids, msg.msg_id)

            if msg.msg_id <= self.dropped_msg_id or self.stored_msg_ids[index:index + 1] == [msg.msg_id]:
                log.debug("Ignoring a message that was received before (msg_id %s)", msg.msg_id)
                continue

            try:
                # The time window applies to every message, including the first one after (re)connecting
                # https://core.telegram.org/mtproto/security_guidelines#checking-msg-id
                time_diff = MsgId.seconds_from_now(msg.msg_id)

                if time_diff > MsgId.MAX_SECONDS_AHEAD:
                    raise SecurityCheckMismatch("The msg_id belongs to over 30 seconds in the future. "
                                                "Most likely the client time has to be synchronized.")

                if time_diff < -MsgId.MAX_SECONDS_BEHIND:
                    raise SecurityCheckMismatch("The msg_id belongs to over 300 seconds in the past. "
                                                "Most likely the client time has to be synchronized.")
            except SecurityCheckMismatch as e:
                log.info("Discarding packet: %s", e)
                await self.connection.close()
                return
            else:
                bisect.insort(self.stored_msg_ids, msg.msg_id)

            if isinstance(msg.body, (raw.types.MsgDetailedInfo, raw.types.MsgNewDetailedInfo)):
                self.pending_acks.add(msg.body.answer_msg_id)
                continue

            # Taken here and not only by a request that waits for its answer: nothing waits for the answers to pings and
            # acks, which were all rejected from the moment the salt expired until the next request
            if isinstance(msg.body, raw.types.BadServerSalt):
                self.salt = msg.body.new_server_salt

            if isinstance(msg.body, raw.types.NewSessionCreated):
                self.salt = msg.body.server_salt
                continue

            if isinstance(msg.body, UnknownObject):
                # It is acknowledged like any other: Telegram would send it again until it is
                log.warning("Ignoring a message with an unknown constructor: %s", hex(msg.body.constructor))
                continue

            msg_id = Session.answered_msg_id(msg.body)

            if msg_id is None and self.client is not None:
                self.loop.create_task(self.client.handle_updates(msg.body))

            if msg_id in self.results:
                self.results[msg_id].value = getattr(msg.body, "result", msg.body)
                self.results[msg_id].event.set()

        # Sending the acks doesn't need to hold up the next packet
        turn.done()

        if len(self.pending_acks) >= self.ACKS_THRESHOLD:
            try:
                await self.send_acks()
            except OSError:
                pass

    async def send_acks(self):
        if not self.pending_acks:
            return

        # More can be added while these are sent
        msg_ids = list(self.pending_acks)
        log.debug("Sending %s acks", len(msg_ids))

        await self.send(raw.types.MsgsAck(msg_ids=msg_ids), False)
        self.pending_acks.difference_update(msg_ids)

    @staticmethod
    def answered_msg_id(body) -> Optional[int]:
        """The msg_id of the request a message from the server answers, None for anything else (e.g. updates)"""
        if isinstance(body, (raw.types.BadMsgNotification, raw.types.BadServerSalt)):
            return body.bad_msg_id

        if isinstance(body, (FutureSalts, raw.types.RpcResult, raw.types.MsgsStateInfo)):
            return body.req_msg_id

        if isinstance(body, raw.types.Pong):
            return body.msg_id

        return None

    async def ping_worker(self):
        log.info("PingTask started")

        while True:
            try:
                await asyncio.wait_for(self.ping_task_event.wait(), self.PING_INTERVAL)
            except asyncio.TimeoutError:
                pass
            else:
                break

            try:
                await self.send(
                    raw.functions.PingDelayDisconnect(
                        ping_id=0, disconnect_delay=self.WAIT_TIMEOUT + 10
                    ), False
                )
                # Those that don't reach ACKS_THRESHOLD: Telegram sends the messages again until they are acknowledged
                await self.send_acks()
            except OSError:
                self.start_restart()
                break
            except RPCError:
                pass

        log.info("PingTask stopped")

    async def recv_worker(self):
        log.info("NetworkTask started")

        while True:
            packet = await self.connection.recv()

            if packet is None or len(packet) == 4:
                if packet:
                    error_code = -Int.read(BytesIO(packet))

                    if error_code == 404:
                        # Closes the connection, which can't be used any more, and tells the disconnect handler
                        if self.is_started.is_set():
                            self.start_restart()

                        raise Unauthorized(
                            "Auth key not found in the system. You must delete your session file "
                            "and log in again with your phone number or bot token."
                        )

                    log.warning(
                        "Server sent transport error: %s (%s)",
                        error_code, Session.TRANSPORT_ERRORS.get(error_code, "unknown error")
                    )

                if self.is_started.is_set():
                    self.start_restart()

                break

            self.loop.create_task(self.handle_packet(packet))

        log.info("NetworkTask stopped")

    async def send(self, data: TLObject, wait_response: bool = True, timeout: float = WAIT_TIMEOUT, retry: int = 0):
        message = self.msg_factory(data)
        msg_id = message.msg_id

        response = Result()

        if wait_response:
            self.results[msg_id] = response

        # Only the type is logged: requests can carry bot tokens, login codes and password proofs
        log.debug("Sent: %s (msg_id %s)", type(data).__name__, msg_id)

        # Taken with the msg_id, so messages are sent in msg_id order however long each one takes to encrypt
        turn = self.send_order.take()

        try:
            payload = await self.loop.run_in_executor(
                pyrogram.crypto_executor,
                mtproto.pack,
                message,
                self.salt,
                self.session_id,
                self.auth_key,
                self.auth_key_id
            )

            await turn.wait()

            connection = self.connection

            try:
                await connection.send(payload)
            except OSError as e:
                self.results.pop(msg_id, None)
                raise e

            response.connection = connection
        except asyncio.CancelledError:
            # A cancelled request (e.g. a part of a failed transfer, whose other parts are cancelled) leaves nothing
            # waiting for its answer behind
            self.results.pop(msg_id, None)
            raise
        finally:
            turn.done()

        if wait_response:
            try:
                await asyncio.wait_for(self.results[msg_id].event.wait(), timeout)
            except asyncio.TimeoutError:
                pass
            except asyncio.CancelledError:
                self.results.pop(msg_id, None)
                raise

            result = self.results.pop(msg_id).value

            if result is None:
                raise TimeoutError("Request timed out")

            if isinstance(result, Exception):
                raise result

            if isinstance(result, raw.types.RpcError):
                if isinstance(data, (raw.functions.InvokeWithoutUpdates, raw.functions.InvokeWithTakeout)):
                    data = data.query

                RPCError.raise_it(result, type(data))

            if isinstance(result, raw.types.BadMsgNotification):
                if retry > 1:
                    raise BadMsgNotification(result.error_code)

                # The request is sent again as a new message, with a new msg_id. The result of that retry is the
                # result of this call: returning the notification itself made callers parse it as their answer.
                # stored_msg_ids holds the server's msg_ids for the replay checks and is left untouched.
                return await self.send(data, wait_response, timeout, retry + 1)

            if isinstance(result, raw.types.BadServerSalt):
                self.salt = result.new_server_salt
                return await self.send(data, wait_response, timeout)

            return result

    async def invoke(
        self,
        query: TLObject,
        retries: int = MAX_RETRIES,
        timeout: float = WAIT_TIMEOUT,
        sleep_threshold: float = SLEEP_THRESHOLD
    ):
        inner_query = query
        server_errors = 0

        while isinstance(inner_query, (
            raw.functions.InvokeWithoutUpdates,
            raw.functions.InvokeWithTakeout,
            raw.functions.InvokeWithBusinessConnection
        )):
            inner_query = inner_query.query

        query_name = ".".join(inner_query.QUALNAME.split(".")[1:])

        while True:
            self.last_used = time.monotonic()

            if self.is_suspended:
                self.resume()

            try:
                await asyncio.wait_for(self.is_started.wait(), self.WAIT_TIMEOUT)
            except asyncio.TimeoutError:
                pass

            try:
                return await self.send(query, timeout=timeout)
            except (FloodWait, FloodPremiumWait) as e:
                amount = e.value

                if amount > sleep_threshold >= 0:
                    raise

                log.warning('[%s] Waiting for %s seconds before continuing (required by "%s")',
                            self.client.name, amount, query_name)

                await asyncio.sleep(amount)
            except (OSError, InternalServerError, ServiceUnavailable) as e:
                # A message whose random_id was used already went out before: sending it again only gets the same answer
                if retries == 0 or isinstance(e, RandomIdDuplicate):
                    raise e from None

                if isinstance(inner_query, Session.NOT_RESENT):
                    log.warning('[%s] Not sending "%s" again after: %s. It may have been carried out anyway',
                                self.client.name, query_name, str(e) or repr(e))

                    if isinstance(e, TimeoutError):
                        raise TimeoutError(
                            f'"{query_name}" timed out and was not sent again: it may have been carried out anyway'
                        ) from e

                    raise

                (log.warning if retries < 2 else log.info)(
                    '[%s] Retrying "%s" due to: %s',
                    Session.MAX_RETRIES - retries + 1,
                    query_name, str(e) or repr(e)
                )

                retries -= 1
                delay = 0.5

                # Telegram's servers need a moment to recover: all retries used to be over within a few seconds
                if isinstance(e, (InternalServerError, ServiceUnavailable)):
                    delay = min(0.5 * 2 ** server_errors, self.MAX_SERVER_ERROR_DELAY)
                    server_errors += 1

                await asyncio.sleep(delay)
