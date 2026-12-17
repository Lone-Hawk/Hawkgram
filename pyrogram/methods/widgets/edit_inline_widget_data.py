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

import pyrogram
from pyrogram import raw, utils
from ..messages.inline_session import get_session


class EditInlineWidgetData:
    async def edit_inline_widget_data(
        self: "pyrogram.Client",
        inline_message_id: str,
        public_data: str = None,
        chat_data: str = None
    ) -> bool:
        """Change the data of a widget in a message sent via the bot in inline mode.

        Pass *public_data*, *chat_data* or both; data that isn't passed is left unchanged.

        .. include:: /_includes/usable-by/bots.rst

        Parameters:
            inline_message_id (``str``):
                Identifier of the inline message.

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

                await app.edit_inline_widget_data(inline_message_id, public_data='{"clicks": 42}')
        """
        if public_data is None and chat_data is None:
            raise ValueError("Pass public_data, chat_data or both")

        unpacked = utils.unpack_inline_message_id(inline_message_id)
        session = await get_session(self, unpacked.dc_id)

        return await session.invoke(
            raw.functions.messages.EditInlineBotMessageWidgetData(
                id=unpacked,
                public_data=public_data,
                chat_data=chat_data
            ),
            sleep_threshold=self.sleep_threshold
        )
