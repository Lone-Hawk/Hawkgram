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

import pyrogram
from pyrogram import raw, types, utils

from .inline_session import get_session


class EditInlineRichMessage:
    async def edit_inline_rich_message(
        self: "pyrogram.Client",
        inline_message_id: str,
        html: Optional[str] = None,
        markdown: Optional[str] = None,
        rich_message: Optional[Union["types.RichMessage", "types.InputRichMessage"]] = None,
        blocks: Optional[List["types.RichBlock"]] = None,
        is_rtl: Optional[bool] = None,
        disable_auto_links: Optional[bool] = None,
        reply_markup: "types.InlineKeyboardMarkup" = None
    ) -> bool:
        """Edit a rich message sent as the result of an inline query.

        Pass exactly one of *html*, *markdown*, *blocks* or *rich_message*.

        .. include:: /_includes/usable-by/bots.rst

        Parameters:
            inline_message_id (``str``):
                Identifier of the inline message.

            html (``str``, *optional*):
                HTML-formatted text of the message.

            markdown (``str``, *optional*):
                Markdown-formatted text of the message.

            rich_message (:obj:`~pyrogram.types.InputRichMessage` | :obj:`~pyrogram.types.RichMessage`, *optional*):
                The rich message to show instead.

            blocks (List of :obj:`~pyrogram.types.RichBlock`, *optional*):
                Blocks of the message.

            is_rtl (``bool``, *optional*):
                Pass True to show the message from right to left.

            disable_auto_links (``bool``, *optional*):
                Pass True to disable automatic detection of links, email addresses and similar entities.

            reply_markup (:obj:`~pyrogram.types.InlineKeyboardMarkup`, *optional*):
                An inline keyboard.

        Returns:
            ``bool``: On success, True is returned.

        Example:
            .. code-block:: python

                await app.edit_inline_rich_message(inline_message_id, markdown="# Updated notes")
        """
        unpacked = utils.unpack_inline_message_id(inline_message_id)
        session = await get_session(self, unpacked.dc_id)

        return await session.invoke(
            raw.functions.messages.EditInlineBotMessage(
                id=unpacked,
                rich_message=await types.RichMessage._build_input(
                    self,
                    html=html,
                    markdown=markdown,
                    rich_message=rich_message,
                    blocks=blocks,
                    is_rtl=is_rtl,
                    disable_auto_links=disable_auto_links
                ),
                reply_markup=await reply_markup.write(self) if reply_markup else None
            ),
            sleep_threshold=self.sleep_threshold
        )
