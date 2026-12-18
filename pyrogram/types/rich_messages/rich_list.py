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


class RichList(RichBlock):
    """A bulleted or numbered list in a rich message.

    Parameters:
        items (List of ``str`` | :obj:`~pyrogram.raw.base.RichText` | List of :obj:`~pyrogram.types.RichBlock`):
            Items of the list. An item is a text, or a list of blocks for an item made of several blocks.

        is_ordered (``bool``, *optional*):
            Pass True for a numbered list.

        start (``int``, *optional*):
            For numbered lists, the number of the first item. Defaults to 1.
    """

    def __init__(
        self,
        items: List[Union[str, "raw.base.RichText", List["RichBlock"]]],
        is_ordered: bool = None,
        start: int = None
    ):
        super().__init__()

        self.items = items
        self.is_ordered = is_ordered
        self.start = start

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        items = []

        for item in self.items:
            is_blocks = isinstance(item, (list, tuple))

            if is_blocks:
                content = {"blocks": await write_blocks(client, list(item), parse_mode, files)}
            else:
                content = {"text": await parse_rich_text(client, item, parse_mode)}

            if self.is_ordered:
                kind = raw.types.PageListOrderedItemBlocks if is_blocks else raw.types.PageListOrderedItemText
            else:
                kind = raw.types.PageListItemBlocks if is_blocks else raw.types.PageListItemText

            items.append(kind(**content))

        if self.is_ordered:
            return raw.types.PageBlockOrderedList(items=items, start=self.start)

        return raw.types.PageBlockList(items=items)
