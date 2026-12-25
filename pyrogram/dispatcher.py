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
import logging
from collections import OrderedDict
from typing import Any

import pyrogram
from pyrogram import raw, types, utils
from pyrogram.handler_threads import call_handler
from pyrogram.waiting import Handling, current_handling
from pyrogram.handlers import (
  BotBusinessConnectHandler,
  BotBusinessMessageHandler,
  CallbackQueryHandler,
  MessageHandler,
  EditedMessageHandler,
  EditedBotBusinessMessageHandler,
  ErrorHandler,
  DeletedMessagesHandler,
  DeletedBotBusinessMessagesHandler,
  MessageReactionUpdatedHandler,
  MessageReactionCountUpdatedHandler,
  UserStatusHandler,
  RawUpdateHandler,
  InlineQueryHandler,
  PollHandler,
  ShippingQueryHandler,
  PreCheckoutQueryHandler,
  ConversationHandler,
  ChosenInlineResultHandler,
  ChatMemberUpdatedHandler,
  ChatJoinRequestHandler,
  StoryHandler,
  PurchasedPaidMediaHandler,
  EphemeralMessageHandler,
  EditedEphemeralMessageHandler,
  DeletedEphemeralMessagesHandler,
  GuestChatQueryHandler,
  WidgetDataUpdatedHandler,
  WidgetQueryHandler,
  ManagedBotUpdatedHandler
)
from pyrogram.raw.types import (
    UpdateNewMessage, UpdateNewChannelMessage, UpdateNewScheduledMessage,
    UpdateBotBusinessConnect,
    UpdateBotNewBusinessMessage, UpdateBotDeleteBusinessMessage, UpdateBotEditBusinessMessage,
    UpdateEditMessage, UpdateEditChannelMessage,
    UpdateDeleteMessages, UpdateDeleteChannelMessages,
    UpdateBotCallbackQuery, UpdateInlineBotCallbackQuery, UpdateBotPrecheckoutQuery,
    UpdateUserStatus, UpdateBotInlineQuery, UpdateMessagePoll,
    UpdateBotInlineSend, UpdateChatParticipant, UpdateChannelParticipant, UpdateBotStopped,
    UpdateBotChatInviteRequester, UpdateStory,
    UpdateBotMessageReaction,
    UpdateBotMessageReactions,
    UpdateBotShippingQuery,
    UpdateBusinessBotCallbackQuery,
    UpdateBotPurchasedPaidMedia,
    UpdateNewEphemeralMessage, UpdateEditEphemeralMessage, UpdateDeleteEphemeralMessages,
    UpdateEphemeralBotCallbackQuery,
    UpdateBotGuestChatQuery,
    UpdateBotWidgetQuery, UpdateInlineBotWidgetQuery, UpdateBotWidgetCopyQuery,
    UpdateBotProfileWidgetQuery,
    UpdateMessageWidgetData, UpdateBotProfileWidgetData, UpdateBotProfileWidget,
    UpdateManagedBot
)

log = logging.getLogger(__name__)


class Dispatcher:
    # Seconds that stop() gives to handlers that are still doing something
    STOP_TIMEOUT = 30

    NEW_MESSAGE_UPDATES = (UpdateNewMessage, UpdateNewChannelMessage, UpdateNewScheduledMessage)
    NEW_BOT_BUSINESS_MESSAGE_UPDATES = (UpdateBotNewBusinessMessage,)
    EDIT_MESSAGE_UPDATES = (UpdateEditMessage, UpdateEditChannelMessage)
    EDIT_BOT_BUSINESS_MESSAGE_UPDATES = (UpdateBotEditBusinessMessage,)
    DELETE_MESSAGES_UPDATES = (UpdateDeleteMessages, UpdateDeleteChannelMessages)
    DELETE_BOT_BUSINESS_MESSAGES_UPDATES = (UpdateBotDeleteBusinessMessage,)
    CALLBACK_QUERY_UPDATES = (
        UpdateBotCallbackQuery, UpdateInlineBotCallbackQuery, UpdateBusinessBotCallbackQuery,
        UpdateEphemeralBotCallbackQuery
    )
    CHAT_MEMBER_UPDATES = (UpdateChatParticipant, UpdateChannelParticipant, UpdateBotStopped,)
    USER_STATUS_UPDATES = (UpdateUserStatus,)
    BOT_INLINE_QUERY_UPDATES = (UpdateBotInlineQuery,)
    POLL_UPDATES = (UpdateMessagePoll,)
    CHOSEN_INLINE_RESULT_UPDATES = (UpdateBotInlineSend,)
    CHAT_JOIN_REQUEST_UPDATES = (UpdateBotChatInviteRequester,)
    NEW_STORY_UPDATES = (UpdateStory,)
    MESSAGE_BOT_NA_REACTION_UPDATES = (UpdateBotMessageReaction,)
    MESSAGE_BOT_A_REACTION_UPDATES = (UpdateBotMessageReactions,)
    BOT_BUSSINESS_CONNECT_UPDATES = (UpdateBotBusinessConnect,)
    PRE_CHECKOUT_QUERY_UPDATES = (UpdateBotPrecheckoutQuery,)
    SHIPPING_QUERY_UPDATES = (UpdateBotShippingQuery,)
    PURCHASED_PAID_MEDIA_UPDATES = (UpdateBotPurchasedPaidMedia,)
    NEW_EPHEMERAL_MESSAGE_UPDATES = (UpdateNewEphemeralMessage,)
    EDIT_EPHEMERAL_MESSAGE_UPDATES = (UpdateEditEphemeralMessage,)
    DELETE_EPHEMERAL_MESSAGES_UPDATES = (UpdateDeleteEphemeralMessages,)
    GUEST_CHAT_QUERY_UPDATES = (UpdateBotGuestChatQuery,)
    WIDGET_QUERY_UPDATES = (
        UpdateBotWidgetQuery, UpdateInlineBotWidgetQuery, UpdateBotWidgetCopyQuery, UpdateBotProfileWidgetQuery
    )
    WIDGET_DATA_UPDATES = (UpdateMessageWidgetData, UpdateBotProfileWidgetData, UpdateBotProfileWidget)
    MANAGED_BOT_UPDATES = (UpdateManagedBot,)

    def __init__(self, client: "pyrogram.Client"):
        self.client = client
        self.loop = utils.get_event_loop()

        self.handler_worker_tasks = []
        self.locks_list = []
        # Workers that aren't needed any more: as many as this leave once they have handled an update
        self.spare_workers = 0
        # Workers whose handler waits for an answer (see pyrogram.waiting)
        self.waiting_workers = set()
        self.is_stopping = False
        self.error_handlers = []

        # Filled by queue_update, which keeps it from growing without end
        self.updates_queue = asyncio.Queue()
        self.dropped_updates = 0
        self.groups = OrderedDict()

        self.conversation_handler = ConversationHandler()
        self.groups[0] = [self.conversation_handler]

        async def message_parser(update, users, chats):
            return (
                await pyrogram.types.Message._parse(self.client, update.message, users, chats,
                                                    is_scheduled=isinstance(update, UpdateNewScheduledMessage)),
                MessageHandler
            )

        async def bot_business_message_parser(update, users, chats):
            return (
                await pyrogram.types.Message._parse(
                    self.client,
                    update.message,
                    users,
                    chats,
                    business_connection_id=update.connection_id
                ),
                BotBusinessMessageHandler
            )

        async def edited_message_parser(update, users, chats):
            # Edited messages are parsed the same way as new messages, but the handler is different
            parsed, _ = await message_parser(update, users, chats)

            return (
                parsed,
                EditedMessageHandler
            )

        async def edited_bot_business_message_parser(update, users, chats):
            # Edited messages are parsed the same way as new messages, but the handler is different
            parsed, _ = await bot_business_message_parser(update, users, chats)

            return (
                parsed,
                EditedBotBusinessMessageHandler
            )

        async def deleted_messages_parser(update, users, chats):
            return (
                utils.parse_deleted_messages(self.client, update),
                DeletedMessagesHandler
            )

        async def deleted_bot_business_messages_parser(update, users, chats):
            return (
                utils.parse_deleted_messages(self.client, update, business_connection_id=update.connection_id),
                DeletedBotBusinessMessagesHandler
            )

        async def callback_query_parser(update, users, chats):
            return (
                await pyrogram.types.CallbackQuery._parse(self.client, update, users, chats),
                CallbackQueryHandler
            )

        async def user_status_parser(update, users, chats):
            return (
                pyrogram.types.User._parse_user_status(self.client, update),
                UserStatusHandler
            )

        async def inline_query_parser(update, users, chats):
            return (
                pyrogram.types.InlineQuery._parse(self.client, update, users),
                InlineQueryHandler
            )

        async def poll_parser(update, users, chats):
            return (
                await pyrogram.types.Poll._parse_update(self.client, update, users),
                PollHandler
            )

        async def chosen_inline_result_parser(update, users, chats):
            return (
                pyrogram.types.ChosenInlineResult._parse(self.client, update, users),
                ChosenInlineResultHandler
            )

        async def chat_member_updated_parser(update, users, chats):
            return (
                pyrogram.types.ChatMemberUpdated._parse(self.client, update, users, chats),
                ChatMemberUpdatedHandler
            )

        async def chat_join_request_parser(update, users, chats):
            return (
                pyrogram.types.ChatJoinRequest._parse(self.client, update, users, chats),
                ChatJoinRequestHandler
            )

        async def story_parser(update, users, chats):
            return (
                await pyrogram.types.Story._parse(self.client, update.story, update.peer),
                StoryHandler
            )

        async def shipping_query_parser(update, users, chats):
            return (
                await pyrogram.types.ShippingQuery._parse(self.client, update, users),
                ShippingQueryHandler
            )

        async def pre_checkout_query_parser(update, users, chats):
            return (
                await pyrogram.types.PreCheckoutQuery._parse(self.client, update, users),
                PreCheckoutQueryHandler
            )

        async def message_bot_na_reaction_parser(update, users, chats):
            return (
                pyrogram.types.MessageReactionUpdated._parse(self.client, update, users, chats),
                MessageReactionUpdatedHandler
            )

        async def message_bot_a_reaction_parser(update, users, chats):
            return (
                pyrogram.types.MessageReactionCountUpdated._parse(self.client, update, users, chats),
                MessageReactionCountUpdatedHandler
            )

        async def bot_business_connect_parser(update, users, chats):
            return (
                await pyrogram.types.BotBusinessConnection._parse(self.client, update.connection),
                BotBusinessConnectHandler
            )

        async def purchased_paid_media_parser(update, users, chats):
            return (
                pyrogram.types.PurchasedPaidMedia._parse(self.client, update, users),
                PurchasedPaidMediaHandler
            )

        async def ephemeral_message_parser(update, users, chats):
            return (
                await pyrogram.types.EphemeralMessage._parse_ephemeral(self.client, update.message, users, chats),
                EphemeralMessageHandler
            )

        async def edited_ephemeral_message_parser(update, users, chats):
            return (
                await pyrogram.types.EphemeralMessage._parse_ephemeral(self.client, update.message, users, chats),
                EditedEphemeralMessageHandler
            )

        async def deleted_ephemeral_messages_parser(update, users, chats):
            try:
                chat = pyrogram.types.Chat._parse_dialog(self.client, update.peer, users, chats)
            except KeyError:
                # The chat isn't included in the update: only its identifier and kind are known
                chat_type = (
                    pyrogram.enums.ChatType.PRIVATE if isinstance(update.peer, raw.types.PeerUser)
                    else pyrogram.enums.ChatType.GROUP if isinstance(update.peer, raw.types.PeerChat)
                    else pyrogram.enums.ChatType.SUPERGROUP
                )
                chat = pyrogram.types.Chat(id=utils.get_peer_id(update.peer), type=chat_type, client=self.client)

            return (
                pyrogram.types.List(
                    pyrogram.types.EphemeralMessage(id=message_id, chat=chat, client=self.client)
                    for message_id in update.ids
                ),
                DeletedEphemeralMessagesHandler
            )

        async def guest_chat_query_parser(update, users, chats):
            return (
                await pyrogram.types.GuestChatQuery._parse(self.client, update, users, chats),
                GuestChatQueryHandler
            )

        async def widget_query_parser(update, users, chats):
            return (
                pyrogram.types.WidgetQuery._parse(self.client, update, users, chats),
                WidgetQueryHandler
            )

        async def widget_data_updated_parser(update, users, chats):
            return (
                pyrogram.types.WidgetDataUpdated._parse(self.client, update, users, chats),
                WidgetDataUpdatedHandler
            )

        async def managed_bot_updated_parser(update, users, chats):
            return (
                pyrogram.types.ManagedBotUpdated._parse(self.client, update, users),
                ManagedBotUpdatedHandler
            )

        self.update_parsers = {
            Dispatcher.NEW_MESSAGE_UPDATES: message_parser,
            Dispatcher.NEW_BOT_BUSINESS_MESSAGE_UPDATES: bot_business_message_parser,
            Dispatcher.EDIT_MESSAGE_UPDATES: edited_message_parser,
            Dispatcher.EDIT_BOT_BUSINESS_MESSAGE_UPDATES: edited_bot_business_message_parser,
            Dispatcher.DELETE_MESSAGES_UPDATES: deleted_messages_parser,
            Dispatcher.DELETE_BOT_BUSINESS_MESSAGES_UPDATES: deleted_bot_business_messages_parser,
            Dispatcher.CALLBACK_QUERY_UPDATES: callback_query_parser,
            Dispatcher.USER_STATUS_UPDATES: user_status_parser,
            Dispatcher.BOT_INLINE_QUERY_UPDATES: inline_query_parser,
            Dispatcher.POLL_UPDATES: poll_parser,
            Dispatcher.CHOSEN_INLINE_RESULT_UPDATES: chosen_inline_result_parser,
            Dispatcher.CHAT_MEMBER_UPDATES: chat_member_updated_parser,
            Dispatcher.CHAT_JOIN_REQUEST_UPDATES: chat_join_request_parser,
            Dispatcher.NEW_STORY_UPDATES: story_parser,
            Dispatcher.SHIPPING_QUERY_UPDATES: shipping_query_parser,
            Dispatcher.PRE_CHECKOUT_QUERY_UPDATES: pre_checkout_query_parser,
            Dispatcher.MESSAGE_BOT_NA_REACTION_UPDATES: message_bot_na_reaction_parser,
            Dispatcher.MESSAGE_BOT_A_REACTION_UPDATES: message_bot_a_reaction_parser,
            Dispatcher.BOT_BUSSINESS_CONNECT_UPDATES: bot_business_connect_parser,
            Dispatcher.PURCHASED_PAID_MEDIA_UPDATES: purchased_paid_media_parser,
            Dispatcher.NEW_EPHEMERAL_MESSAGE_UPDATES: ephemeral_message_parser,
            Dispatcher.EDIT_EPHEMERAL_MESSAGE_UPDATES: edited_ephemeral_message_parser,
            Dispatcher.DELETE_EPHEMERAL_MESSAGES_UPDATES: deleted_ephemeral_messages_parser,
            Dispatcher.GUEST_CHAT_QUERY_UPDATES: guest_chat_query_parser,
            Dispatcher.WIDGET_QUERY_UPDATES: widget_query_parser,
            Dispatcher.WIDGET_DATA_UPDATES: widget_data_updated_parser,
            Dispatcher.MANAGED_BOT_UPDATES: managed_bot_updated_parser
        }

        self.update_parsers = {key: value for key_tuple, value in self.update_parsers.items() for key in key_tuple}

    async def start(self):
        self.loop = asyncio.get_running_loop()
        # A stop() that was cancelled leaves these behind
        self.is_stopping = False
        self.spare_workers = 0

        if not self.client.no_updates:
            for _ in range(self.client.workers):
                self.add_worker()

            log.info("Started %s HandlerTasks", self.client.workers)

            if not self.client.skip_updates:
                await self.client.recover_gaps()

    async def stop(self):
        if not self.client.no_updates:
            # From here on no worker is added, and each one leaves only when it takes its None
            self.is_stopping = True
            handling = current_handling.get()
            workers = set(self.handler_worker_tasks)

            # A handler can stop the client: its worker can't be waited for, and leaves after the handler
            if handling is not None and not handling.is_done:
                workers.discard(handling.worker)

            for _ in workers:
                self.updates_queue.put_nowait(None)

            await self._wait_for_workers(workers)

            # Workers that were cancelled didn't take theirs, which would end one after the next start
            updates = [self.updates_queue.get_nowait() for _ in range(self.updates_queue.qsize())]

            for update in updates:
                if update is not None:
                    self.updates_queue.put_nowait(update)

            self.is_stopping = False
            self.spare_workers = 0
            self.handler_worker_tasks.clear()
            self.locks_list.clear()
            self.groups.clear()
            # Gives ask and wait_for_message their answers: without it they never got one after a restart
            self.groups[0] = [self.conversation_handler]
            self.error_handlers.clear()

            log.info("Stopped %s HandlerTasks", self.client.workers)

    async def _wait_for_workers(self, workers: set):
        """Wait until the workers have handled what is left in the queue, and end those that only wait for an answer"""
        deadline = self.loop.time() + self.STOP_TIMEOUT

        while workers:
            # When no other worker is left, nobody can give them their answer: stop() used to wait for it forever
            if workers <= self.waiting_workers:
                for worker in workers:
                    worker.cancel()

            # Handlers can start and stop waiting at any time, so this looks again after a moment
            _, workers = await asyncio.wait(workers, timeout=0.1)

            if workers and self.loop.time() > deadline:
                log.warning("Cancelling %s handlers that are still running after %s seconds",
                            len(workers), self.STOP_TIMEOUT)

                for worker in workers:
                    worker.cancel()

                await asyncio.wait(workers, timeout=5)
                return

    def is_queue_full(self) -> bool:
        limit = self.client.max_queued_updates

        return limit is not None and self.updates_queue.qsize() >= limit

    def queue_update(self, update, users: dict, chats: dict):
        """Have an update handled by the next free worker, or drop it when too many are waiting already.

        Waiting for room here instead would only move the updates somewhere else: they come in over the same connection
        as the answers the handlers wait for, so it has to be read in any case.
        """
        if self.is_queue_full():
            if not self.dropped_updates:
                log.warning(
                    "[%s] The queue of updates is full (%s): they come in faster than they are handled. "
                    "New updates are dropped until there is room",
                    self.client.name, self.client.max_queued_updates
                )

            self.dropped_updates += 1
            return

        if self.dropped_updates:
            log.warning("[%s] %s updates were dropped", self.client.name, self.dropped_updates)
            self.dropped_updates = 0

        self.updates_queue.put_nowait((update, users, chats))

    async def queue_recovered_update(self, update, users: dict, chats: dict):
        """The same for an update that was missed, which can wait: Telegram keeps the ones after it"""
        # Without workers (no_updates) there would never be room
        while self.is_queue_full() and self.handler_worker_tasks:
            await asyncio.sleep(0.05)

        self.queue_update(update, users, chats)

    def add_worker(self):
        lock = asyncio.Lock()
        self.locks_list.append(lock)
        self.handler_worker_tasks.append(self.loop.create_task(self.handler_worker(lock)))

    def add_stand_in(self) -> bool:
        """Add a worker for one whose handler is about to wait for an answer. Returns whether it has to be dismissed"""
        if self.is_stopping:
            return False

        if self.spare_workers:
            self.spare_workers -= 1
        else:
            self.add_worker()

        return True

    def dismiss_stand_in(self):
        # Any worker can leave, whichever handles an update next: they are all the same
        self.spare_workers += 1

    def _run_locked(self, update_groups):
        """Apply a change to the handlers once no handler worker is using them.

        Without a running loop (e.g. decorators at import time) no worker can be running, so the change is applied
        right away: a task created on a loop that is never run (the client may be started with asyncio.run, which
        uses a new loop) would leave the handlers unregistered.
        """
        async def fn():
            acquired = []

            try:
                # Workers can be added while this waits for the others
                while lock := next((i for i in self.locks_list if i not in acquired), None):
                    await lock.acquire()
                    acquired.append(lock)

                update_groups()
            finally:
                for lock in acquired:
                    lock.release()

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            if self.loop.is_running():
                # Called from another thread while the client is running: its loop applies the change
                asyncio.run_coroutine_threadsafe(fn(), self.loop)
            else:
                update_groups()
        else:
            loop.create_task(fn())

    def add_handler(self, handler, group: int):
        def update_groups():
            if isinstance(handler, ErrorHandler):
                if handler not in self.error_handlers:
                    self.error_handlers.append(handler)
            else:
                if group not in self.groups:
                    self.groups[group] = []
                    self.groups = OrderedDict(sorted(self.groups.items()))
                self.groups[group].append(handler)

        self._run_locked(update_groups)

    def remove_handler(self, handler, group: int):
        def update_groups():
            if isinstance(handler, ErrorHandler):
                if handler not in self.error_handlers:
                    raise ValueError(
                        f"Error handler {handler} does not exist. Handler was not removed."
                    )
                self.error_handlers.remove(handler)
            else:
                if group not in self.groups:
                    raise ValueError(f"Group {group} does not exist. Handler was not removed.")
                self.groups[group].remove(handler)

        self._run_locked(update_groups)

    async def handler_worker(self, lock: asyncio.Lock):
        # A worker added by a handler that waits starts out with that handler's context
        current_handling.set(None)

        while True:
            packet = await self.updates_queue.get()

            if packet is None:
                break

            try:
                await self._handle_packet(packet, lock)
            except pyrogram.StopPropagation:
                pass
            except Exception as e:
                log.exception(e)
            finally:
                self.updates_queue.task_done()

            # The handler stopped the client, and may have started it again with new workers
            if asyncio.current_task() not in self.handler_worker_tasks:
                break

            if self.spare_workers and not self.is_stopping:
                self.spare_workers -= 1
                self.locks_list.remove(lock)
                self.handler_worker_tasks.remove(asyncio.current_task())
                break

    async def _handle_packet(self, packet, lock: asyncio.Lock):
        update, users, chats = packet
        parser = self.update_parsers.get(type(update))

        parsed_update, handler_type = (
            await parser(update, users, chats)
            if parser is not None else (None, type(None))
        )
        await lock.acquire()
        handling = Handling(self, lock)
        current_handling.set(handling)

        try:
            await self._dispatch_to_handlers(update, users, chats, parsed_update, handler_type)
        finally:
            current_handling.set(None)
            handling.finish()

    async def _dispatch_to_handlers(
        self, update, users, chats, parsed_update, handler_type,
    ):
        # Copies: handlers can be added and removed while one waits for an answer
        for group in list(self.groups.values()):
            for handler in list(group):
                args = await self._match_handler(
                    handler, update, users, chats, parsed_update, handler_type,
                )
                if args is None:
                    continue

                try:
                    await self._execute_handler(handler, *args)
                except pyrogram.StopPropagation:
                    raise
                except pyrogram.ContinuePropagation:
                    continue
                except Exception as error:
                    if parsed_update is not None:
                        await self._handle_exception(parsed_update, error)
                    else:
                        # A raw update handler's error (no parsed update for error handlers) used to vanish unlogged
                        log.exception("Unhandled exception in a raw update handler: %s", error)
                break

    async def _match_handler(
        self, handler, update, users, chats, parsed_update, handler_type,
    ):
        try:
            if isinstance(handler, handler_type):
                if await handler.check(self.client, parsed_update):
                    return (parsed_update,)
            elif isinstance(handler, RawUpdateHandler):
                if await handler.check(self.client, update):
                    return (update, users, chats)
        except Exception as e:
            log.exception(e)

        return None

    async def _execute_handler(self, handler, *args: Any):
        await call_handler(self.client, handler.callback, *args)

    async def _handle_exception(
        self, parsed_update: types.Update, exception: Exception,
    ):
        handled_error = False
        for error_handler in self.error_handlers:
            try:
                if await error_handler.check(
                    self.client, parsed_update, exception,
                ):
                    handled_error = True
                    break
            except pyrogram.StopPropagation:
                raise
            except pyrogram.ContinuePropagation:
                continue
            except Exception as inner_exception:
                log.exception("Error in error handler: %s", inner_exception)

        if not handled_error:
            log.exception("Unhandled exception: %s", exception)
