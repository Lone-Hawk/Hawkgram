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

from typing import Optional, Union

import pyrogram
from pyrogram import enums, raw
from pyrogram.parser.rich_text import parse_rich_text

from ..object import Object

_STYLES = {
    enums.ButtonStyle.PRIMARY: "bg_primary",
    enums.ButtonStyle.DANGER: "bg_danger",
    enums.ButtonStyle.SUCCESS: "bg_success",
    enums.ButtonStyle.LINK: "link",
}


class RichButton(Object):
    """A button inside a rich message, placed in a :obj:`~pyrogram.types.RichButtonRow`.

    Pass exactly one of *url*, *callback_data*, *web_app_url*, *copy_text* or *user_id*.

    Parameters:
        text (``str`` | :obj:`~pyrogram.raw.base.RichText`):
            Label of the button.

        url (``str``, *optional*):
            URL opened when the button is pressed.

        callback_data (``str`` | ``bytes``, *optional*):
            Data sent to the bot in a callback query when the button is pressed; 1-64 bytes.

        web_app_url (``str``, *optional*):
            URL of a Web App opened when the button is pressed; for bots only.

        copy_text (``str``, *optional*):
            Text copied to the clipboard when the button is pressed.

        user_id (``int``, *optional*):
            Identifier of a user whose profile is opened when the button is pressed.

        style (:obj:`~pyrogram.enums.ButtonStyle`, *optional*):
            Look of the button: :obj:`~pyrogram.enums.ButtonStyle.PRIMARY`,
            :obj:`~pyrogram.enums.ButtonStyle.DANGER`, :obj:`~pyrogram.enums.ButtonStyle.SUCCESS`,
            :obj:`~pyrogram.enums.ButtonStyle.LINK` (shown as a link) or the default.
    """

    def __init__(
        self,
        text: Union[str, "raw.base.RichText"],
        url: str = None,
        callback_data: Union[str, bytes] = None,
        web_app_url: str = None,
        copy_text: str = None,
        user_id: int = None,
        style: "enums.ButtonStyle" = enums.ButtonStyle.DEFAULT
    ):
        super().__init__()

        if sum(x is not None for x in (url, callback_data, web_app_url, copy_text, user_id)) != 1:
            raise ValueError("Pass exactly one of url, callback_data, web_app_url, copy_text or user_id")

        self.text = text
        self.url = url
        self.callback_data = callback_data
        self.web_app_url = web_app_url
        self.copy_text = copy_text
        self.user_id = user_id
        self.style = style

    def _write_type(self) -> "raw.base.InlineButtonType":
        if self.url is not None:
            return raw.types.InlineButtonTypeUrl(url=self.url)

        if self.callback_data is not None:
            data = self.callback_data.encode() if isinstance(self.callback_data, str) else self.callback_data
            return raw.types.InlineButtonTypeCallback(data=data)

        if self.web_app_url is not None:
            return raw.types.InlineButtonTypeWebView(url=self.web_app_url)

        if self.copy_text is not None:
            return raw.types.InlineButtonTypeCopy(copy_text=self.copy_text)

        return raw.types.InlineButtonTypeUserProfile(user_id=self.user_id)

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None
    ) -> "raw.types.PageButton":
        flag = _STYLES.get(self.style)

        return raw.types.PageButton(
            text=await parse_rich_text(client, self.text, parse_mode),
            type=self._write_type(),
            style=raw.types.RichButtonStyle(**{flag: True}) if flag else None
        )
