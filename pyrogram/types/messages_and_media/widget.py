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

import zlib
from typing import Optional

import pyrogram
from pyrogram import raw

from ..object import Object

# Telegram accepts at most 32 KB of widget HTML; anything that inflates past this limit is rejected unread.
MAX_WIDGET_HTML_SIZE = 1024 * 1024


def decode_widget_html(payload: bytes) -> Optional[str]:
    """Return the HTML code stored in a widget payload, or None if it can't be read.

    The payload is the HTML compressed with gzip or zlib (both are accepted, like Telegram's own clients do).
    """
    if not payload:
        return None

    try:
        decompressor = zlib.decompressobj(zlib.MAX_WBITS | 32)  # | 32: detect gzip or zlib headers
        html = decompressor.decompress(payload, MAX_WIDGET_HTML_SIZE)

        if decompressor.unconsumed_tail:
            return None

        return html.decode("utf-8") or None
    except (zlib.error, UnicodeDecodeError):
        return None


class Widget(Object):
    """An HTML widget sent by a bot.

    Parameters:
        html (``str``):
            HTML code of the widget.

        width (``int``):
            Width of the widget; 0 if the widget takes the whole width of the message bubble.

        height (``int``):
            Height of the widget; 0 if the height of the widget isn't fixed.

        public_data (``str``, *optional*):
            Public data of the widget. It is kept in copies and forwards of the message.

        chat_data (``str``, *optional*):
            Data of the widget that is specific to the chat.

        widget_id (``int``, *optional*):
            Identifier of the shared widget, if the widget is shared.
            A bot can send a shared widget again with :meth:`~pyrogram.Client.send_widget` and update the public
            data of all its copies at once with :meth:`~pyrogram.Client.edit_widget_data`.

        is_copy (``bool``, *optional*):
            True, if the message is a copy of the widget, for example a forward.

        can_send_queries (``bool``, *optional*):
            True, if the widget can send queries to the bot.

        can_send_background_queries (``bool``, *optional*):
            True, if the widget can send queries to the bot in the background.
    """

    def __init__(
        self,
        *,
        client: "pyrogram.Client" = None,
        html: str,
        width: int,
        height: int,
        public_data: Optional[str] = None,
        chat_data: Optional[str] = None,
        widget_id: Optional[int] = None,
        is_copy: Optional[bool] = None,
        can_send_queries: Optional[bool] = None,
        can_send_background_queries: Optional[bool] = None
    ):
        super().__init__(client)

        self.html = html
        self.width = width
        self.height = height
        self.public_data = public_data
        self.chat_data = chat_data
        self.widget_id = widget_id
        self.is_copy = is_copy
        self.can_send_queries = can_send_queries
        self.can_send_background_queries = can_send_background_queries

    @staticmethod
    def _parse(client, media: "raw.types.MessageMediaWidget") -> Optional["Widget"]:
        html = decode_widget_html(getattr(media, "payload", None))

        if html is None:
            return None

        return Widget(
            client=client,
            html=html,
            width=max(0, media.width or 0),
            height=max(0, media.height or 0),
            public_data=media.public_data,
            chat_data=media.chat_data,
            widget_id=media.widget_id,
            is_copy=bool(media.is_copy),
            can_send_queries=bool(media.can_query),
            can_send_background_queries=bool(media.background_query)
        )
