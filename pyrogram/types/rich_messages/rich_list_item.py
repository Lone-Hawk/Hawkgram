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

from ..object import Object
from .rich_block import RichBlock, write_blocks


class RichListItem(Object):
    """An item of a :obj:`~pyrogram.types.RichList`, with a checkbox or its own number.

    Pass either *text* or *blocks*.

    Parameters:
        text (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Text of the item.

        blocks (List of :obj:`~pyrogram.types.RichBlock`, *optional*):
            Blocks of the item, for an item made of several blocks.

        is_checked (``bool``, *optional*):
            Pass True for a checked checkbox or False for an empty one. By default the item has no checkbox.

        value (``int``, *optional*):
            For numbered lists, the number of the item.

        style (:obj:`~pyrogram.enums.RichListStyle`, *optional*):
            For numbered lists, how the number of the item is written. Defaults to the style of the list.
    """

    def __init__(
        self,
        text: Union[str, "raw.base.RichText"] = None,
        blocks: List["RichBlock"] = None,
        is_checked: bool = None,
        value: int = None,
        style: Optional["enums.RichListStyle"] = None
    ):
        super().__init__()

        if (text is None) == (blocks is None):
            raise ValueError("Pass either text or blocks")

        self.text = text
        self.blocks = blocks
        self.is_checked = is_checked
        self.value = value
        self.style = style

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None,
        is_ordered: bool = False
    ) -> Union["raw.base.PageListItem", "raw.base.PageListOrderedItem"]:
        fields = dict(checkbox=True if self.is_checked is not None else None, checked=self.is_checked or None)

        if self.blocks is not None:
            kind = raw.types.PageListOrderedItemBlocks if is_ordered else raw.types.PageListItemBlocks
            fields["blocks"] = await write_blocks(client, self.blocks, parse_mode, files)
        else:
            kind = raw.types.PageListOrderedItemText if is_ordered else raw.types.PageListItemText
            fields["text"] = await parse_rich_text(client, self.text, parse_mode)

        if is_ordered:
            fields.update(value=self.value, type=self.style.value if self.style is not None else None)

        return kind(**fields)
