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

from typing import Optional

from pyrogram import raw

from ..messages_and_media.widget import decode_widget_html
from ..object import Object


class BotProfileWidget(Object):
    """An HTML widget shown instead of the profile of a bot.

    Parameters:
        html (``str``):
            HTML code of the widget.

        public_data (``str``, *optional*):
            Public data of the widget.

        chat_data (``str``, *optional*):
            Data of the widget that is specific to the current user.

        can_send_queries (``bool``, *optional*):
            True, if the widget can send queries to the bot.

        can_send_background_queries (``bool``, *optional*):
            True, if the widget can send queries to the bot in the background.
    """

    def __init__(
        self,
        *,
        html: str,
        public_data: Optional[str] = None,
        chat_data: Optional[str] = None,
        can_send_queries: Optional[bool] = None,
        can_send_background_queries: Optional[bool] = None
    ):
        super().__init__()

        self.html = html
        self.public_data = public_data
        self.chat_data = chat_data
        self.can_send_queries = can_send_queries
        self.can_send_background_queries = can_send_background_queries

    @staticmethod
    def _parse(widget: Optional["raw.types.BotProfileWidget"]) -> Optional["BotProfileWidget"]:
        if not isinstance(widget, raw.types.BotProfileWidget):
            return None

        html = decode_widget_html(widget.payload)

        if html is None:
            return None

        return BotProfileWidget(
            html=html,
            public_data=widget.public_data,
            chat_data=widget.chat_data,
            can_send_queries=bool(widget.can_query),
            can_send_background_queries=bool(widget.background_query)
        )
