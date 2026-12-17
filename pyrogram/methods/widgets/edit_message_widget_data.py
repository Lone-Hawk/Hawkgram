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

from typing import Union

import pyrogram
from pyrogram import raw


class EditMessageWidgetData:
    async def edit_message_widget_data(
        self: "pyrogram.Client",
        chat_id: Union[int, str],
        message_id: int,
        public_data: str = None,
        chat_data: str = None
    ) -> bool:
        """Change the data of a widget sent by the bot.

        Pass *public_data*, *chat_data* or both; data that isn't passed is left unchanged.

        .. include:: /_includes/usable-by/bots.rst

        Parameters:
            chat_id (``int`` | ``str``):
                Unique identifier (int) or username (str) of the target chat.
                For your personal cloud (Saved Messages) you can simply use "me" or "self".
                For a contact that exists in your Telegram address book you can use his phone number (str).
                You can also use chat public link in form of *t.me/<username>* (str).

            message_id (``int``):
                Identifier of the message with the widget.

            public_data (``str``, *optional*):
                New public data of the widget.

            chat_data (``str``, *optional*):
                New data of the widget that is specific to the chat.

        Returns:
            ``bool``: True on success.

        Raises:
            ValueError: In case neither *public_data* nor *chat_data* is passed.

        Example:
            .. code-block:: python

                await app.edit_message_widget_data(chat_id, message_id, public_data='{"clicks": 42}')
        """
        if public_data is None and chat_data is None:
            raise ValueError("Pass public_data, chat_data or both")

        await self.invoke(
            raw.functions.messages.EditMessageWidgetData(
                peer=await self.resolve_peer(chat_id),
                id=message_id,
                public_data=public_data,
                chat_data=chat_data
            )
        )

        return True
