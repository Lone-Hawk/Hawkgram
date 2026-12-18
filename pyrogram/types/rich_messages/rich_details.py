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


class RichDetails(RichBlock):
    """A collapsible section of a rich message: a title that opens to show its blocks when tapped.

    Parameters:
        title (``str`` | :obj:`~pyrogram.raw.base.RichText`):
            Title of the section, always shown.

        blocks (List of :obj:`~pyrogram.types.RichBlock`):
            Blocks shown when the section is open.

        is_open (``bool``, *optional*):
            Pass True to show the section open at first.
    """

    def __init__(
        self,
        title: Union[str, "raw.base.RichText"],
        blocks: List["RichBlock"],
        is_open: bool = None
    ):
        super().__init__()

        self.title = title
        self.blocks = blocks
        self.is_open = is_open

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        return raw.types.PageBlockDetails(
            title=await parse_rich_text(client, self.title, parse_mode),
            blocks=await write_blocks(client, self.blocks, parse_mode, files),
            open=self.is_open or None
        )
