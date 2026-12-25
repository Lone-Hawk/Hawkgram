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


from typing import List, Optional, Union

from pyrogram import enums, raw

from .input_media import InputMedia
from ..messages_and_media import MessageEntity


class InputMediaWidget(InputMedia):
    """An HTML widget to replace the content of a message with.
    It is intended to be used with :meth:`~pyrogram.Client.edit_message_media` and
    :meth:`~pyrogram.Client.edit_inline_media`, by bots only.

    Pass either *html* for a new widget, or *widget_id* for an existing shared widget. To send a widget as a new
    message, use :meth:`~pyrogram.Client.send_widget`.

    Parameters:
        html (``str``, *optional*):
            HTML code of the widget; 1-32768 bytes, at most 4096 bytes once compressed.

        width (``int``, *optional*):
            Width of the widget; 0 (the default) to take the whole width of the message bubble.

        height (``int``, *optional*):
            Height of the widget; 0 (the default) if the height of the widget isn't fixed.

        public_data (``str``, *optional*):
            Public data of the widget, kept in copies and forwards of the message.

        chat_data (``str``, *optional*):
            Data of the widget that is specific to the chat.

        caption (``str``, *optional*):
            Caption of the widget, 0-1024 characters.

        parse_mode (:obj:`~pyrogram.enums.ParseMode`, *optional*):
            By default, texts are parsed using both Markdown and HTML styles.
            You can combine both syntaxes together.

        caption_entities (List of :obj:`~pyrogram.types.MessageEntity`, *optional*):
            List of special entities that appear in the caption, which can be specified instead of *parse_mode*.

        allow_queries (``bool``, *optional*):
            Pass True to let the widget send queries to the bot (see :meth:`~pyrogram.Client.on_widget_query`).

        is_shared (``bool``, *optional*):
            Pass True to create a shared widget, which can be sent again by its identifier.

        widget_id (``int``, *optional*):
            Identifier of an existing shared widget to use instead of *html*.
    """

    def __init__(
        self,
        html: Optional[str] = None,
        width: int = 0,
        height: int = 0,
        public_data: Optional[str] = None,
        chat_data: Optional[str] = None,
        caption: str = "",
        parse_mode: Optional["enums.ParseMode"] = None,
        caption_entities: List[MessageEntity] = None,
        allow_queries: Optional[bool] = None,
        is_shared: Optional[bool] = None,
        widget_id: Optional[int] = None
    ):
        if (html is None) == (widget_id is None):
            raise ValueError("Pass either html or widget_id")

        # Widgets have no file
        super().__init__("", caption, parse_mode, caption_entities)

        self.html = html
        self.width = width
        self.height = height
        self.public_data = public_data
        self.chat_data = chat_data
        self.allow_queries = allow_queries
        self.is_shared = is_shared
        self.widget_id = widget_id

    def write(self) -> Union["raw.types.InputMediaWidget", "raw.types.InputMediaWidgetId"]:
        if self.widget_id is not None:
            return raw.types.InputMediaWidgetId(widget_id=self.widget_id, chat_data=self.chat_data)

        return raw.types.InputMediaWidget(
            width=self.width,
            height=self.height,
            html=self.html,
            public_data=self.public_data,
            chat_data=self.chat_data,
            allow_queries=self.allow_queries or None,
            shared_widget=self.is_shared or None
        )
