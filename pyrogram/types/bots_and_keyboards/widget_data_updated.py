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
from pyrogram import raw, types

from ..object import Object
from ..update import Update

WidgetDataUpdate = Union[
    "raw.types.UpdateMessageWidgetData",
    "raw.types.UpdateBotProfileWidgetData",
    "raw.types.UpdateBotProfileWidget"
]


class WidgetDataUpdated(Object, Update):
    """The data of an HTML widget changed, or the profile widget of a bot was replaced or removed.

    For a widget in a message, *chat* and *message_id* are set. For the profile widget of a bot, *bot_id* is.

    Parameters:
        chat (:obj:`~pyrogram.types.Chat`, *optional*):
            For widgets in messages, the chat the message is in.

        message_id (``int``, *optional*):
            For widgets in messages, identifier of the message with the widget.

        bot_id (``int``, *optional*):
            For profile widgets, identifier of the bot.

        public_data (``str``, *optional*):
            New public data of the widget. None if the update doesn't include it.

        public_data_hash (``int``, *optional*):
            Hash of the new public data, which can be passed to :meth:`~pyrogram.Client.get_widget_public_data` or
            :meth:`~pyrogram.Client.get_bot_profile_widget_public_data`.

        chat_data (``str``, *optional*):
            New data of the widget that is specific to the chat, or to the current user for profile widgets.
            None if the update doesn't include it.

        profile_widget (:obj:`~pyrogram.types.BotProfileWidget`, *optional*):
            The new profile widget, if the bot replaced the whole widget and its HTML can be read.

        is_removed (``bool``, *optional*):
            True if the bot has no profile widget any more, False if it has a new one.
            None if only the data of a widget changed.
    """

    def __init__(
        self,
        *,
        client: "pyrogram.Client" = None,
        chat: Optional["types.Chat"] = None,
        message_id: Optional[int] = None,
        bot_id: Optional[int] = None,
        public_data: Optional[str] = None,
        public_data_hash: Optional[int] = None,
        chat_data: Optional[str] = None,
        profile_widget: Optional["types.BotProfileWidget"] = None,
        is_removed: Optional[bool] = None
    ):
        super().__init__(client)

        self.chat = chat
        self.message_id = message_id
        self.bot_id = bot_id
        self.public_data = public_data
        self.public_data_hash = public_data_hash
        self.chat_data = chat_data
        self.profile_widget = profile_widget
        self.is_removed = is_removed

    @staticmethod
    def _parse(
        client: "pyrogram.Client",
        update: WidgetDataUpdate,
        users: Dict[int, "raw.types.User"],
        chats: Dict[int, "raw.types.Chat"]
    ) -> "WidgetDataUpdated":
        if isinstance(update, raw.types.UpdateMessageWidgetData):
            return WidgetDataUpdated(
                client=client,
                chat=types.WidgetQuery._parse_chat(client, update.peer, users, chats),
                message_id=update.msg_id,
                public_data=update.public_data,
                public_data_hash=update.public_data_hash,
                chat_data=update.chat_data
            )

        if isinstance(update, raw.types.UpdateBotProfileWidgetData):
            return WidgetDataUpdated(client=client, bot_id=update.bot_id, chat_data=update.chat_data)

        widget = update.widget

        return WidgetDataUpdated(
            client=client,
            bot_id=update.bot_id,
            public_data=getattr(widget, "public_data", None),
            public_data_hash=getattr(widget, "public_data_hash", None),
            chat_data=getattr(widget, "chat_data", None),
            profile_widget=types.BotProfileWidget._parse(widget),
            is_removed=widget is None
        )
