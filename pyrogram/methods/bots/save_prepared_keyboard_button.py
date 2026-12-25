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
from pyrogram import raw, types, utils


class SavePreparedKeyboardButton:
    async def save_prepared_keyboard_button(
        self: "pyrogram.Client",
        user_id: Union[int, str],
        button: "types.KeyboardButton"
    ) -> str:
        """Store a keyboard button that a Mini App can show to a user.

        .. include:: /_includes/usable-by/bots.rst

        Parameters:
            user_id (``int`` | ``str``):
                Unique identifier (int) or username (str) of the user who can use the button.

            button (:obj:`~pyrogram.types.KeyboardButton`):
                The button. It must be one with *request_user*, *request_chat* or *request_managed_bot*.

        Returns:
            ``str``: On success, the identifier of the prepared button is returned. Pass it to the Mini App.

        Example:
            .. code-block:: python

                from pyrogram.types import KeyboardButton, RequestPeerTypeUser

                button_id = await app.save_prepared_keyboard_button(
                    user_id,
                    KeyboardButton("Choose a friend", request_user=RequestPeerTypeUser(button_id=1))
                )
        """
        r = await self.invoke(
            raw.functions.bots.RequestWebViewButton(
                user_id=utils.get_input_user(await self.resolve_peer(user_id)),
                button=button.write()
            )
        )

        return r.webapp_req_id
