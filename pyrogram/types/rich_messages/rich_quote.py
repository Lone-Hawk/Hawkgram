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
from pyrogram import enums, raw
from pyrogram.parser.rich_text import parse_rich_text

from .rich_block import RichBlock, write_blocks


class RichQuote(RichBlock):
    """A quote in a rich message.

    Pass either *text* for a quote of one paragraph, or *blocks* for a quote made of other blocks.

    Parameters:
        text (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Text of the quote.

        blocks (List of :obj:`~pyrogram.types.RichBlock`, *optional*):
            Blocks inside the quote.

        credit (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Who or what is quoted, shown under the quote.

        is_collapsed (``bool``, *optional*):
            Pass True to show the quote collapsed, with a button to expand it.
    """

    def __init__(
        self,
        text: Union[str, "raw.base.RichText"] = None,
        blocks: List["RichBlock"] = None,
        credit: Union[str, "raw.base.RichText"] = None,
        is_collapsed: bool = None
    ):
        super().__init__()

        if (text is None) == (blocks is None):
            raise ValueError("Pass either text or blocks")

        self.text = text
        self.blocks = blocks
        self.credit = credit
        self.is_collapsed = is_collapsed

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        credit = await parse_rich_text(client, self.credit, parse_mode)

        if self.blocks is not None:
            return raw.types.PageBlockBlockquoteBlocks(
                blocks=await write_blocks(client, self.blocks, parse_mode, files),
                caption=credit,
                collapsed=self.is_collapsed or None
            )

        return raw.types.PageBlockBlockquote(
            text=await parse_rich_text(client, self.text, parse_mode),
            caption=credit,
            collapsed=self.is_collapsed or None
        )
