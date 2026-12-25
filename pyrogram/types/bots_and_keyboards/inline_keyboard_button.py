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

from typing import Union, Optional

import pyrogram
from pyrogram import raw
from pyrogram import types
from pyrogram import enums
from ..object import Object
from .button_style import read_button_style, write_button_style


class InlineKeyboardButton(Object):
    """One button of an inline keyboard.

    You must use exactly one of the optional fields.

    Parameters:
        text (``str``):
            Label text on the button.

        callback_data (``str`` | ``bytes``, *optional*):
            Data to be sent in a callback query to the bot when button is pressed, 1-64 bytes.

        url (``str``, *optional*):
            HTTP url to be opened when button is pressed.

        web_app (:obj:`~pyrogram.types.WebAppInfo`, *optional*):
            Description of the `Web App <https://core.telegram.org/bots/webapps>`_ that will be launched when the user
            presses the button. The Web App will be able to send an arbitrary message on behalf of the user using the
            method :meth:`~pyrogram.Client.answer_web_app_query`. Available only in private chats between a user and the
            bot.

        login_url (:obj:`~pyrogram.types.LoginUrl`, *optional*):
             An HTTP URL used to automatically authorize the user. Can be used as a replacement for
             the `Telegram Login Widget <https://core.telegram.org/widgets/login>`_.

        user_id (``int``, *optional*):
            User id, for links to the user profile.

        switch_inline_query (``str``, *optional*):
            If set, pressing the button will prompt the user to select one of their chats, open that chat and insert
            the bot's username and the specified inline query in the input field. Can be empty, in which case just
            the bot's username will be inserted.Note: This offers an easy way for users to start using your bot in
            inline mode when they are currently in a private chat with it. Especially useful when combined with
            switch_pm… actions – in this case the user will be automatically returned to the chat they switched from,
            skipping the chat selection screen.

        switch_inline_query_current_chat (``str``, *optional*):
            If set, pressing the button will insert the bot's username and the specified inline query in the current
            chat's input field. Can be empty, in which case only the bot's username will be inserted.This offers a
            quick way for the user to open your bot in inline mode in the same chat – good for selecting something
            from multiple options.

        callback_game (:obj:`~pyrogram.types.CallbackGame`, *optional*):
            Description of the game that will be launched when the user presses the button.
            **NOTE**: This type of button **must** always be the first button in the first row.

        callback_data_with_password (``bytes``, *optional*):
            A button that asks for the 2-step verification password of the current user and then sends a callback query to a bot Data to be sent to the bot via a callback query.

        copy_text (``str``, *optional*):
            A button that copies the text to the clipboard.
            
        icon_custom_emoji_id (``str``, *optional*):
            Identifier of the custom emoji that must be shown on the button.

        style (:obj:`~pyrogram.enums.ButtonStyle`, *optional*):
            Style of the button.

        switch_inline_query_chosen_chat (:obj:`~pyrogram.types.SwitchInlineQueryChosenChat`, *optional*):
            Like *switch_inline_query*, but the user can only choose from some kinds of chat.

        disabled (``bool``, *optional*):
            Pass True for a button that does nothing. Received buttons of a type that Hawkgram doesn't know yet are
            also read as disabled ones.
    """

    def __init__(
        self,
        text: str,
        callback_data: Optional[Union[str, bytes]] = None,
        url: Optional[str] = None,
        web_app: Optional["types.WebAppInfo"] = None,
        login_url: Optional["types.LoginUrl"] = None,
        user_id: Optional[int] = None,
        switch_inline_query: Optional[str] = None,
        switch_inline_query_current_chat: Optional[str] = None,
        callback_game: Optional["types.CallbackGame"] = None,
        requires_password: Optional[bool] = None,
        copy_text: Optional[str] = None,
        icon_custom_emoji_id: Optional[str] = None,
        style: "enums.ButtonStyle" = enums.ButtonStyle.DEFAULT,
        switch_inline_query_chosen_chat: Optional["types.SwitchInlineQueryChosenChat"] = None,
        disabled: Optional[bool] = None
    ):
        super().__init__()

        self.text = str(text)
        self.callback_data = callback_data
        self.url = url
        self.web_app = web_app
        self.login_url = login_url
        self.user_id = user_id
        self.switch_inline_query = switch_inline_query
        self.switch_inline_query_current_chat = switch_inline_query_current_chat
        self.callback_game = callback_game
        self.requires_password = requires_password
        self.copy_text = copy_text
        self.icon_custom_emoji_id = icon_custom_emoji_id
        self.style = style
        self.switch_inline_query_chosen_chat = switch_inline_query_chosen_chat
        self.disabled = disabled

    @staticmethod
    def read(b: "raw.types.KeyboardInlineButton"):
        button_type = b.type
        button_style, icon_custom_emoji_id = read_button_style(b.style)

        if isinstance(button_type, raw.types.InlineButtonTypeCallback):
            # Try decode data to keep it as string, but if fails, fallback to bytes so we don't lose any information,
            # instead of decoding by ignoring/replacing errors.
            try:
                data = button_type.data.decode()
            except UnicodeDecodeError:
                data = button_type.data

            return InlineKeyboardButton(
                text=b.text,
                callback_data=data,
                requires_password=getattr(button_type, "requires_password", None),
                style=button_style,
                icon_custom_emoji_id=icon_custom_emoji_id
            )

        if isinstance(button_type, raw.types.InlineButtonTypeUrl):
            return InlineKeyboardButton(
                text=b.text,
                url=button_type.url,
                style=button_style,
                icon_custom_emoji_id=icon_custom_emoji_id
            )

        if isinstance(button_type, raw.types.InlineButtonTypeUrlAuth):
            return InlineKeyboardButton(
                text=b.text,
                login_url=types.LoginUrl.read(button_type),
                style=button_style,
                icon_custom_emoji_id=icon_custom_emoji_id
            )

        if isinstance(button_type, raw.types.InlineButtonTypeUserProfile):
            return InlineKeyboardButton(
                text=b.text,
                user_id=button_type.user_id,
                style=button_style,
                icon_custom_emoji_id=icon_custom_emoji_id
            )

        if isinstance(button_type, raw.types.InlineButtonTypeSwitchInline):
            if button_type.same_peer:
                return InlineKeyboardButton(
                    text=b.text,
                    switch_inline_query_current_chat=button_type.query,
                    style=button_style,
                    icon_custom_emoji_id=icon_custom_emoji_id
                )
            else:
                chosen_chat = types.SwitchInlineQueryChosenChat._parse(button_type)

                return InlineKeyboardButton(
                    text=b.text,
                    switch_inline_query=button_type.query if chosen_chat is None else None,
                    switch_inline_query_chosen_chat=chosen_chat,
                    style=button_style,
                    icon_custom_emoji_id=icon_custom_emoji_id
                )

        if isinstance(button_type, raw.types.InlineButtonTypeGame):
            return InlineKeyboardButton(
                text=b.text,
                callback_game=types.CallbackGame(),
                style=button_style,
                icon_custom_emoji_id=icon_custom_emoji_id
            )

        if isinstance(button_type, raw.types.InlineButtonTypeWebView):
            return InlineKeyboardButton(
                text=b.text,
                web_app=types.WebAppInfo(
                    url=button_type.url
                ),
                style=button_style,
                icon_custom_emoji_id=icon_custom_emoji_id
            )

        if isinstance(button_type, raw.types.InlineButtonTypeCopy):
            return types.InlineKeyboardButton(
                text=b.text,
                copy_text=button_type.copy_text,
                style=button_style,
                icon_custom_emoji_id=icon_custom_emoji_id
            )

        if isinstance(button_type, raw.types.InlineButtonTypeBuy):
            return types.InlineKeyboardButtonBuy.read(b)

        # Disabled buttons, and types of newer layers, which can't be used either
        return InlineKeyboardButton(
            text=b.text,
            disabled=True,
            style=button_style,
            icon_custom_emoji_id=icon_custom_emoji_id
        )

    async def write(self, client: "pyrogram.Client"):
        style = write_button_style(self.style, self.icon_custom_emoji_id)

        if self.callback_data is not None:
            # Telegram only wants bytes, but we are allowed to pass strings too, for convenience.
            data = bytes(self.callback_data, "utf-8") if isinstance(self.callback_data, str) else self.callback_data

            return raw.types.KeyboardInlineButton(
                text=self.text,
                type=raw.types.InlineButtonTypeCallback(
                    data=data,
                    requires_password=self.requires_password
                ),
                style=style
            )

        if self.url is not None:
            return raw.types.KeyboardInlineButton(
                text=self.text,
                type=raw.types.InlineButtonTypeUrl(url=self.url),
                style=style
            )

        if self.login_url is not None:
            return self.login_url.write(
                text=self.text,
                bot=await client.resolve_peer(self.login_url.bot_username or "self"),
                style=style
            )

        if self.user_id is not None:
            return raw.types.KeyboardInlineButton(
                text=self.text,
                type=raw.types.InputInlineButtonTypeUserProfile(
                    user_id=await client.resolve_peer(self.user_id)
                ),
                style=style
            )

        if self.switch_inline_query is not None:
            return raw.types.KeyboardInlineButton(
                text=self.text,
                type=raw.types.InlineButtonTypeSwitchInline(
                    query=self.switch_inline_query
                ),
                style=style
            )

        if self.switch_inline_query_chosen_chat is not None:
            return raw.types.KeyboardInlineButton(
                text=self.text,
                type=self.switch_inline_query_chosen_chat.write(),
                style=style
            )

        if self.switch_inline_query_current_chat is not None:
            return raw.types.KeyboardInlineButton(
                text=self.text,
                type=raw.types.InlineButtonTypeSwitchInline(
                    query=self.switch_inline_query_current_chat,
                    same_peer=True
                ),
                style=style
            )

        if self.callback_game is not None:
            return raw.types.KeyboardInlineButton(
                text=self.text,
                type=raw.types.InlineButtonTypeGame(),
                style=style
            )

        if self.web_app is not None:
            return raw.types.KeyboardInlineButton(
                text=self.text,
                type=raw.types.InlineButtonTypeWebView(url=self.web_app.url),
                style=style
            )

        if self.copy_text is not None:
            return raw.types.KeyboardInlineButton(
                text=self.text,
                type=raw.types.InlineButtonTypeCopy(copy_text=self.copy_text),
                style=style
            )

        if self.disabled:
            return raw.types.KeyboardInlineButton(
                text=self.text,
                type=raw.types.InlineButtonTypeDisabled(),
                style=style
            )

        raise ValueError(f"The inline button {self.text!r} does nothing: use one of the optional fields, "
                         f"or disabled=True if that's intended")
