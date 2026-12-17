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
from pyrogram import raw, types


class GetWidgetPublicData:
    async def get_widget_public_data(
        self: "pyrogram.Client",
        chat_id: Union[int, str],
        message_id: int,
        hash: int = 0
    ) -> "types.WidgetPublicData":
        """Get the current public data of a widget in a message.

        .. include:: /_includes/usable-by/users.rst

        Parameters:
            chat_id (``int`` | ``str``):
                Unique identifier (int) or username (str) of the target chat.
                For your personal cloud (Saved Messages) you can simply use "me" or "self".
                For a contact that exists in your Telegram address book you can use his phone number (str).
                You can also use chat public link in form of *t.me/<username>* (str).

            message_id (``int``):
                Identifier of the message with the widget.

            hash (``int``, *optional*):
                Hash of the data from a previous call; the data is returned only if it changed since.

        Returns:
            :obj:`~pyrogram.types.WidgetPublicData`: The public data and how long to wait before asking again.

        Example:
            .. code-block:: python

                public = await app.get_widget_public_data(chat_id, message_id)
                print(public.data, public.poll_period)
        """
        r = await self.invoke(
            raw.functions.messages.GetWidgetPublicData(
                peer=await self.resolve_peer(chat_id),
                msg_id=message_id,
                hash=hash
            )
        )

        return types.WidgetPublicData._parse(r)
