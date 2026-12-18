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

from .rich_block import RichBlock

_HEADINGS = {
    1: raw.types.PageBlockHeading1,
    2: raw.types.PageBlockHeading2,
    3: raw.types.PageBlockHeading3,
    4: raw.types.PageBlockHeading4,
    5: raw.types.PageBlockHeading5,
    6: raw.types.PageBlockHeading6,
}


class RichHeading(RichBlock):
    """A heading in a rich message.

    Parameters:
        text (``str`` | :obj:`~pyrogram.raw.base.RichText`):
            Text of the heading.

        size (``int``, *optional*):
            Size of the heading, from 1 (the largest, the default) to 6 (the smallest).
    """

    def __init__(self, text: Union[str, "raw.base.RichText"], size: int = 1):
        super().__init__()

        if size not in _HEADINGS:
            raise ValueError("The size of a heading must be from 1 to 6")

        self.text = text
        self.size = size

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        return _HEADINGS[self.size](text=await parse_rich_text(client, self.text, parse_mode))
