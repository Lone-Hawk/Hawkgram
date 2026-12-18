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

from .rich_block import RichBlock
from .rich_list_item import RichListItem


class RichList(RichBlock):
    """A bulleted or numbered list in a rich message.

    Parameters:
        items (List of ``str`` | :obj:`~pyrogram.types.RichListItem` | List of :obj:`~pyrogram.types.RichBlock`):
            Items of the list. An item is a text, a list of blocks for an item made of several blocks, or a
            :obj:`~pyrogram.types.RichListItem` for an item with a checkbox or its own number.

        is_ordered (``bool``, *optional*):
            Pass True for a numbered list.

        start (``int``, *optional*):
            For numbered lists, the number of the first item. Defaults to 1.

        style (:obj:`~pyrogram.enums.RichListStyle`, *optional*):
            For numbered lists, how the numbers are written: as numbers (the default), letters or Roman numerals.

        is_reversed (``bool``, *optional*):
            For numbered lists, pass True to count down.
    """

    def __init__(
        self,
        items: List[Union[str, "raw.base.RichText", "RichListItem", List["RichBlock"]]],
        is_ordered: bool = None,
        start: int = None,
        style: Optional["enums.RichListStyle"] = None,
        is_reversed: bool = None
    ):
        super().__init__()

        self.items = items
        self.is_ordered = is_ordered
        self.start = start
        self.style = style
        self.is_reversed = is_reversed

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        items = []

        for item in self.items:
            if not isinstance(item, RichListItem):
                item = RichListItem(blocks=list(item)) if isinstance(item, (list, tuple)) else RichListItem(item)

            items.append(await item.write(client, parse_mode, files, bool(self.is_ordered)))

        if self.is_ordered:
            return raw.types.PageBlockOrderedList(
                items=items,
                start=self.start,
                type=self.style.value if self.style is not None else None,
                reversed=self.is_reversed or None
            )

        return raw.types.PageBlockList(items=items)
