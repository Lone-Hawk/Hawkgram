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
from pyrogram.raw.all import layer
from pyrogram.raw.core import TLObject, MsgContainer, Int, FutureSalts
from .internals import MsgId, MsgFactory, Sequencer

log = logging.getLogger(__name__)


class Result:
    def __init__(self):
        self.value = None
        self.event = asyncio.Event()


class Session:
    START_TIMEOUT = 2
    WAIT_TIMEOUT = 15
    SLEEP_THRESHOLD = 10
    MAX_RETRIES = 10
    ACKS_THRESHOLD = 10
    PING_INTERVAL = 5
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

        self.stored_msg_ids = []

        self.ping_task = None
        self.ping_task_event = asyncio.Event()

        self.recv_task = None

        # Messages are encrypted and packets decrypted in the shared crypto pool. Its one thread happens to return them
        # in order, but pyrogram.crypto_executor can be replaced by a bigger pool; these keep sending and processing
        # them in order whatever the pool (see Sequencer). New ones for each connection.
        self.send_order = Sequencer()
        self.packet_order = Sequencer()

        self.is_started = asyncio.Event()

        self.loop = asyncio.get_event_loop()

    async def start(self):
        while True:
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

                self.ping_task = self.loop.create_task(self.ping_worker())

                log.info("Session initialized: Layer %s", layer)
                log.info("Device: %s - %s", self.client.device_model, self.client.app_version)
                log.info("System: %s (%s)", self.client.system_version, self.client.lang_code)
            except AuthKeyDuplicated as e:
                await self.stop()
                raise e
            except (OSError, RPCError):
                await self.stop()
            except Exception as e:
                await self.stop()
                raise e
            else:
                break

        self.is_started.set()

        log.info("Session started")

    async def stop(self):
        self.is_started.clear()

        self.stored_msg_ids.clear()

        self.ping_task_event.set()

        if self.ping_task is not None:
            await self.ping_task

        self.ping_task_event.clear()

        await self.connection.close()

        if self.recv_task:
            await self.recv_task

        if not self.is_media and callable(self.client.disconnect_handler):
            try:
                await self.client.disconnect_handler(self.client)
            except Exception as e:
                log.exception(e)

        log.info("Session stopped")

    async def restart(self):
        await self.stop()
        await self.start()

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
            self.loop.create_task(self.restart())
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

            try:
                if len(self.stored_msg_ids) > Session.STORED_MSG_IDS_MAX_SIZE:
                    del self.stored_msg_ids[:Session.STORED_MSG_IDS_MAX_SIZE // 2]

                if self.stored_msg_ids:
                    if msg.msg_id < self.stored_msg_ids[0]:
                        raise SecurityCheckMismatch("The msg_id is lower than all the stored values")

                    if msg.msg_id in self.stored_msg_ids:
                        raise SecurityCheckMismatch("The msg_id is equal to any of the stored values")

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

            if isinstance(msg.body, raw.types.NewSessionCreated):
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
            log.debug("Sending %s acks", len(self.pending_acks))

            try:
                await self.send(raw.types.MsgsAck(msg_ids=list(self.pending_acks)), False)
            except OSError:
                pass
            else:
                self.pending_acks.clear()

    @staticmethod
    def answered_msg_id(body) -> Optional[int]:
        """The msg_id of the request a message from the server answers, None for anything else (e.g. updates)"""
        if isinstance(body, (raw.types.BadMsgNotification, raw.types.BadServerSalt)):
            return body.bad_msg_id

        if isinstance(body, (FutureSalts, raw.types.RpcResult)):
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
            except OSError:
                self.loop.create_task(self.restart())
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
                        raise Unauthorized(
                            "Auth key not found in the system. You must delete your session file "
                            "and log in again with your phone number or bot token."
                        )

                    log.warning(
                        "Server sent transport error: %s (%s)",
                        error_code, Session.TRANSPORT_ERRORS.get(error_code, "unknown error")
                    )

                if self.is_started.is_set():
                    self.loop.create_task(self.restart())

                break

            self.loop.create_task(self.handle_packet(packet))

        log.info("NetworkTask stopped")

    async def send(self, data: TLObject, wait_response: bool = True, timeout: float = WAIT_TIMEOUT, retry: int = 0):
        message = self.msg_factory(data)
        msg_id = message.msg_id

        if wait_response:
            self.results[msg_id] = Result()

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

            try:
                await self.connection.send(payload)
            except OSError as e:
                self.results.pop(msg_id, None)
                raise e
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
        try:
            await asyncio.wait_for(self.is_started.wait(), self.WAIT_TIMEOUT)
        except asyncio.TimeoutError:
            pass

        inner_query = query

        while isinstance(inner_query, (
            raw.functions.InvokeWithoutUpdates,
            raw.functions.InvokeWithTakeout,
            raw.functions.InvokeWithBusinessConnection
        )):
            inner_query = inner_query.query

        query_name = ".".join(inner_query.QUALNAME.split(".")[1:])

        while True:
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

                await asyncio.sleep(0.5)

                # The caller's sleep_threshold applies to the retries too, not only to the first attempt
                return await self.invoke(query, retries - 1, timeout, sleep_threshold)
