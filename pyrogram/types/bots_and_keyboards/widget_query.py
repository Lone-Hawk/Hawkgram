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

from typing import Dict, Optional, Union

import pyrogram
from pyrogram import enums, raw, types, utils

from ..object import Object
from ..update import Update

WidgetQueryUpdate = Union[
    "raw.types.UpdateBotWidgetQuery",
    "raw.types.UpdateInlineBotWidgetQuery",
    "raw.types.UpdateBotWidgetCopyQuery",
    "raw.types.UpdateBotProfileWidgetQuery"
]


class WidgetQuery(Object, Update):
    """A query sent to the bot by one of its HTML widgets.

    Widgets sent with :meth:`~pyrogram.Client.send_widget` (when *allow_queries* is True) and the profile widget of
    the bot can send queries to it. Answer each query with :meth:`~pyrogram.Client.answer_widget_query` or the
    :meth:`~pyrogram.types.WidgetQuery.answer` bound method.

    Parameters:
        id (``str``):
            Unique identifier of the query, used to answer it.

        source (:obj:`~pyrogram.enums.WidgetQuerySource`):
            Where the query came from: a message, an inline message, a copy of a shared widget or the profile widget.

        from_user (:obj:`~pyrogram.types.User`):
            The user who sent the query.

        type (:obj:`~pyrogram.enums.WidgetQueryType`):
            Type of the query.

        data (``bytes``):
            Data of the query.

        with_wallet (``bool``, *optional*):
            For :obj:`~pyrogram.enums.WidgetQueryType.DATA` queries, True if the TON wallet card of the user is sent
            along with the query (see *wallet_card*).

        wallet (:obj:`~pyrogram.types.WidgetQueryWallet`, *optional*):
            For :obj:`~pyrogram.enums.WidgetQueryType.SIGN_DATA` and
            :obj:`~pyrogram.enums.WidgetQueryType.SENT_TRANSACTION` queries, the wallet that signed the data or sent
            the transaction.

        sign_data (``str``, *optional*):
            For :obj:`~pyrogram.enums.WidgetQueryType.SIGN_DATA` queries, the JSON-serialized signed data.

        msg_hash (``str``, *optional*):
            For :obj:`~pyrogram.enums.WidgetQueryType.SENT_TRANSACTION` queries, the msg_hash of the transaction.

        wallet_card (:obj:`~pyrogram.types.WidgetQueryWallet`, *optional*):
            The TON wallet card of the user who sent the query, if the user shared it.

        chat (:obj:`~pyrogram.types.Chat`, *optional*):
            For queries from a message, the chat the message is in.

        message_id (``int``, *optional*):
            For queries from a message, identifier of the message with the widget.

        inline_message_id (``str``, *optional*):
            For queries from an inline message, identifier of the message with the widget.

        chat_instance (``str``, *optional*):
            For queries from a message or an inline message, an identifier that uniquely corresponds to the chat
            the message was sent to.

        chat_type (``str``, *optional*):
            For queries from a message or an inline message, the type of the chat the message was sent to.

        widget_id (``int``, *optional*):
            Identifier of the shared widget the query came from, if the widget is shared.
    """

    def __init__(
        self,
        *,
        client: "pyrogram.Client" = None,
        id: str,
        source: "enums.WidgetQuerySource",
        from_user: "types.User",
        type: "enums.WidgetQueryType",
        data: bytes,
        with_wallet: Optional[bool] = None,
        wallet: Optional["types.WidgetQueryWallet"] = None,
        sign_data: Optional[str] = None,
        msg_hash: Optional[str] = None,
        wallet_card: Optional["types.WidgetQueryWallet"] = None,
        chat: Optional["types.Chat"] = None,
        message_id: Optional[int] = None,
        inline_message_id: Optional[str] = None,
        chat_instance: Optional[str] = None,
        chat_type: Optional[str] = None,
        widget_id: Optional[int] = None
    ):
        super().__init__(client)

        self.id = id
        self.source = source
        self.from_user = from_user
        self.type = type
        self.data = data
        self.with_wallet = with_wallet
        self.wallet = wallet
        self.sign_data = sign_data
        self.msg_hash = msg_hash
        self.wallet_card = wallet_card
        self.chat = chat
        self.message_id = message_id
        self.inline_message_id = inline_message_id
        self.chat_instance = chat_instance
        self.chat_type = chat_type
        self.widget_id = widget_id

    @staticmethod
    def _parse_chat(client, peer: "raw.base.Peer", users: dict, chats: dict) -> "types.Chat":
        try:
            return types.Chat._parse_dialog(client, peer, users, chats)
        except KeyError:
            # The chat isn't included in the update: only its identifier and kind are known
            chat_type = (
                enums.ChatType.PRIVATE if isinstance(peer, raw.types.PeerUser)
                else enums.ChatType.GROUP if isinstance(peer, raw.types.PeerChat)
                else enums.ChatType.SUPERGROUP
            )
            return types.Chat(id=utils.get_peer_id(peer), type=chat_type, client=client)

    @staticmethod
    def _parse(
        client: "pyrogram.Client",
        update: WidgetQueryUpdate,
        users: Dict[int, "raw.types.User"],
        chats: Dict[int, "raw.types.Chat"]
    ) -> "WidgetQuery":
        query_type = update.query_type
        with_wallet = wallet = sign_data = msg_hash = None

        if isinstance(query_type, raw.types.WidgetQueryTypeData):
            parsed_type = enums.WidgetQueryType.DATA
            with_wallet = bool(query_type.with_wallet)
        elif isinstance(query_type, raw.types.WidgetQueryTypeSignData):
            parsed_type = enums.WidgetQueryType.SIGN_DATA
            wallet = types.WidgetQueryWallet._parse(query_type.wallet)
            sign_data = getattr(query_type.sign_data, "data", None)
        elif isinstance(query_type, raw.types.WidgetQueryTypeSentTransaction):
            parsed_type = enums.WidgetQueryType.SENT_TRANSACTION
            wallet = types.WidgetQueryWallet._parse(query_type.wallet)
            msg_hash = query_type.msg_hash
        else:
            parsed_type = enums.WidgetQueryType.UNKNOWN

        chat = message_id = inline_message_id = chat_instance = chat_type = None

        if isinstance(update, raw.types.UpdateBotWidgetQuery):
            source = enums.WidgetQuerySource.MESSAGE
            chat = WidgetQuery._parse_chat(client, update.peer, users, chats)
            message_id = update.msg_id
        elif isinstance(update, raw.types.UpdateInlineBotWidgetQuery):
            source = enums.WidgetQuerySource.INLINE_MESSAGE
            inline_message_id = utils.pack_inline_message_id(update.inline_message_id)
        elif isinstance(update, raw.types.UpdateBotWidgetCopyQuery):
            source = enums.WidgetQuerySource.SHARED_WIDGET_COPY
        else:
            source = enums.WidgetQuerySource.BOT_PROFILE

        if source in (enums.WidgetQuerySource.MESSAGE, enums.WidgetQuerySource.INLINE_MESSAGE):
            chat_instance = str(update.chat_instance)
            chat_type = update.chat_type

        return WidgetQuery(
            client=client,
            id=str(update.query_id),
            source=source,
            from_user=types.User._parse(client, users.get(update.user_id, None)),
            type=parsed_type,
            data=update.data,
            with_wallet=with_wallet,
            wallet=wallet,
            sign_data=sign_data,
            msg_hash=msg_hash,
            wallet_card=types.WidgetQueryWallet._parse(getattr(update, "wallet_card", None)),
            chat=chat,
            message_id=message_id,
            inline_message_id=inline_message_id,
            chat_instance=chat_instance,
            chat_type=chat_type,
            widget_id=getattr(update, "widget_id", None) or None
        )

    async def answer(self, data: str = None) -> bool:
        """Bound method *answer* of :obj:`~pyrogram.types.WidgetQuery`.

        Use as a shortcut for:

        .. code-block:: python

            await client.answer_widget_query(query.id, data)

        Example:
            .. code-block:: python

                await query.answer('{"ok": true}')

        Parameters:
            data (``str``, *optional*):
                Data to return to the widget.

        Returns:
            ``bool``: True on success.
        """
        return await self._client.answer_widget_query(self.id, data)
