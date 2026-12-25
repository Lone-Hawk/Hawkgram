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


class GetPreparedKeyboardButton:
    async def get_prepared_keyboard_button(
        self: "pyrogram.Client",
        bot_id: Union[int, str],
        prepared_button_id: str
    ) -> "types.KeyboardButton":
        """Get a keyboard button that a bot stored for its Mini App.

        .. include:: /_includes/usable-by/users.rst

        Parameters:
            bot_id (``int`` | ``str``):
                Unique identifier (int) or username (str) of the bot.

            prepared_button_id (``str``):
                Identifier of the prepared button, as returned to the bot by
                :meth:`~pyrogram.Client.save_prepared_keyboard_button`.

        Returns:
            :obj:`~pyrogram.types.KeyboardButton`: On success, the button is returned.

        Example:
            .. code-block:: python

                button = await app.get_prepared_keyboard_button("some_bot", prepared_button_id)
                print(button.text)
        """
        r = await self.invoke(
            raw.functions.bots.GetRequestedWebViewButton(
                bot=utils.get_input_user(await self.resolve_peer(bot_id)),
                webapp_req_id=prepared_button_id
            )
        )
        button = types.KeyboardButton.read(r)

        # Buttons that only have a text are read as a string
        return types.KeyboardButton(button) if isinstance(button, str) else button
