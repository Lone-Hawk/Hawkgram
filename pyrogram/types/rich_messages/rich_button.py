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
from pyrogram import enums, raw, types, utils
from pyrogram.parser.rich_text import parse_rich_text

from ..object import Object

_STYLES = {
    enums.ButtonStyle.PRIMARY: "bg_primary",
    enums.ButtonStyle.DANGER: "bg_danger",
    enums.ButtonStyle.SUCCESS: "bg_success",
    enums.ButtonStyle.LINK: "link",
}


class RichButton(Object):
    """A button inside a rich message, placed in a :obj:`~pyrogram.types.RichButtonRow` or inside a text.

    Pass exactly one of *url*, *callback_data*, *web_app_url*, *copy_text*, *user_id*, *login_url*,
    *switch_inline_query*, *switch_inline_query_current_chat*, *switch_inline_query_chosen_chat* or *is_disabled*.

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
            :obj:`~pyrogram.enums.ButtonStyle.LINK` (shown as a link, for callback buttons only) or the default.

        login_url (:obj:`~pyrogram.types.LoginUrl`, *optional*):
            An HTTPS URL that logs the user in automatically. Not for ephemeral messages.

        switch_inline_query (``str``, *optional*):
            Lets the user choose a chat and writes the bot's username and this inline query there. Can be empty.

        switch_inline_query_current_chat (``str``, *optional*):
            Writes the bot's username and this inline query in the current chat. Can be empty.

        is_disabled (``bool``, *optional*):
            Pass True for a button that does nothing.

        switch_inline_query_chosen_chat (:obj:`~pyrogram.types.SwitchInlineQueryChosenChat`, *optional*):
            Like *switch_inline_query*, but the user can only choose from some kinds of chat.
    """

    def __init__(
        self,
        text: Union[str, "raw.base.RichText"],
        url: str = None,
        callback_data: Union[str, bytes] = None,
        web_app_url: str = None,
        copy_text: str = None,
        user_id: int = None,
        style: "enums.ButtonStyle" = enums.ButtonStyle.DEFAULT,
        login_url: "pyrogram.types.LoginUrl" = None,
        switch_inline_query: str = None,
        switch_inline_query_current_chat: str = None,
        is_disabled: bool = None,
        switch_inline_query_chosen_chat: "pyrogram.types.SwitchInlineQueryChosenChat" = None
    ):
        super().__init__()

        actions = (url, callback_data, web_app_url, copy_text, user_id, login_url, switch_inline_query,
                   switch_inline_query_current_chat, switch_inline_query_chosen_chat, is_disabled or None)

        if sum(x is not None for x in actions) != 1:
            raise ValueError("Pass exactly one of url, callback_data, web_app_url, copy_text, user_id, login_url, "
                             "switch_inline_query, switch_inline_query_current_chat, switch_inline_query_chosen_chat "
                             "or is_disabled")

        self.text = text
        self.url = url
        self.callback_data = callback_data
        self.web_app_url = web_app_url
        self.copy_text = copy_text
        self.user_id = user_id
        self.style = style
        self.login_url = login_url
        self.switch_inline_query = switch_inline_query
        self.switch_inline_query_current_chat = switch_inline_query_current_chat
        self.is_disabled = is_disabled
        self.switch_inline_query_chosen_chat = switch_inline_query_chosen_chat

    @staticmethod
    def _parse(button: "raw.types.PageButton", text: str) -> Optional["RichButton"]:
        """Read a received button with the given text; None if it does something this type can't do."""
        t = raw.types
        action = button.type

        if isinstance(action, t.InlineButtonTypeUrl):
            kwargs = dict(url=action.url)
        elif isinstance(action, t.InlineButtonTypeCallback) and not action.requires_password:
            try:
                kwargs = dict(callback_data=action.data.decode())
            except UnicodeDecodeError:
                kwargs = dict(callback_data=action.data)
        elif isinstance(action, t.InlineButtonTypeWebView):
            kwargs = dict(web_app_url=action.url)
        elif isinstance(action, t.InlineButtonTypeCopy):
            kwargs = dict(copy_text=action.copy_text)
        elif isinstance(action, t.InlineButtonTypeUserProfile):
            kwargs = dict(user_id=action.user_id)
        elif isinstance(action, t.InlineButtonTypeUrlAuth):
            kwargs = dict(login_url=types.LoginUrl.read(action))
        elif isinstance(action, t.InlineButtonTypeSwitchInline):
            chosen_chat = types.SwitchInlineQueryChosenChat._parse(action)

            if action.same_peer:
                kwargs = dict(switch_inline_query_current_chat=action.query)
            elif chosen_chat is not None:
                kwargs = dict(switch_inline_query_chosen_chat=chosen_chat)
            else:
                kwargs = dict(switch_inline_query=action.query)
        elif isinstance(action, t.InlineButtonTypeDisabled):
            kwargs = dict(is_disabled=True)
        else:
            return None

        style = next((s for s, flag in _STYLES.items() if getattr(button.style, flag, None)), enums.ButtonStyle.DEFAULT)

        return RichButton(text, style=style, **kwargs)

    async def _write_type(self, client: "pyrogram.Client") -> "raw.base.InlineButtonType":
        if self.url is not None:
            return raw.types.InlineButtonTypeUrl(url=self.url)

        if self.callback_data is not None:
            data = self.callback_data.encode() if isinstance(self.callback_data, str) else self.callback_data
            return raw.types.InlineButtonTypeCallback(data=data)

        if self.web_app_url is not None:
            return raw.types.InlineButtonTypeWebView(url=self.web_app_url)

        if self.copy_text is not None:
            return raw.types.InlineButtonTypeCopy(copy_text=self.copy_text)

        if self.user_id is not None:
            return raw.types.InputInlineButtonTypeUserProfile(
                user_id=utils.get_input_user(await client.resolve_peer(self.user_id))
            )

        if self.login_url is not None:
            bot = await client.resolve_peer(self.login_url.bot_username or "self")

            return raw.types.InputInlineButtonTypeUrlAuth(
                url=self.login_url.url,
                bot=utils.get_input_user(bot),
                fwd_text=self.login_url.forward_text,
                request_write_access=self.login_url.request_write_access or None
            )

        if self.switch_inline_query is not None:
            return raw.types.InlineButtonTypeSwitchInline(query=self.switch_inline_query)

        if self.switch_inline_query_current_chat is not None:
            return raw.types.InlineButtonTypeSwitchInline(query=self.switch_inline_query_current_chat, same_peer=True)

        if self.switch_inline_query_chosen_chat is not None:
            return self.switch_inline_query_chosen_chat.write()

        return raw.types.InlineButtonTypeDisabled()

    def _write_style(self) -> Optional["raw.types.RichButtonStyle"]:
        flag = _STYLES.get(self.style)

        return raw.types.RichButtonStyle(**{flag: True}) if flag else None

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None
    ) -> "raw.types.PageButton":
        return raw.types.PageButton(
            text=await parse_rich_text(client, self.text, parse_mode),
            type=await self._write_type(client),
            style=self._write_style()
        )

    async def write_inline(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None
    ) -> "raw.base.RichText":
        return raw.types.TextButton(
            text=await parse_rich_text(client, self.text, parse_mode),
            type=await self._write_type(client),
            style=self._write_style()
        )
