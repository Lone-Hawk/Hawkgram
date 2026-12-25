#  Hawkgram - Telegram MTProto API Client Library for Python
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
from typing import Optional

import pyrogram
from pyrogram import enums, raw

from ..object import Object
from .button_style import read_button_style, write_button_style


class InlineKeyboardButtonBuy(Object):
    """One button of the inline keyboard.
    For simple invoice buttons.

    Parameters:
        text (``str``):
            Text of the button. If none of the optional fields are used, it will be sent as a message when
            the button is pressed.

        style (:obj:`~pyrogram.enums.ButtonStyle`, *optional*):
            Style of the button.

        icon_custom_emoji_id (``str``, *optional*):
            Identifier of the custom emoji that must be shown on the button.
    """

    def __init__(
        self,
        text: str,
        style: "enums.ButtonStyle" = enums.ButtonStyle.DEFAULT,
        icon_custom_emoji_id: Optional[str] = None
    ):
        super().__init__()

        self.text = str(text)
        self.style = style
        self.icon_custom_emoji_id = icon_custom_emoji_id

    @staticmethod
    def read(b):
        style, icon_custom_emoji_id = read_button_style(b.style)

        return InlineKeyboardButtonBuy(
            text=b.text,
            style=style,
            icon_custom_emoji_id=icon_custom_emoji_id
        )

    async def write(self, _: "pyrogram.Client"):
        return raw.types.KeyboardInlineButton(
            text=self.text,
            type=raw.types.InlineButtonTypeBuy(),
            style=write_button_style(self.style, self.icon_custom_emoji_id)
        )
