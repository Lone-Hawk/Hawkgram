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
from pyrogram.raw.core import TLObject

from ..object import Object


class RichBlock(Object):
    """Base class of the blocks of a rich message to send.

    Use one of its subclasses: :obj:`~pyrogram.types.RichHeading`, :obj:`~pyrogram.types.RichParagraph`,
    :obj:`~pyrogram.types.RichFooter`, :obj:`~pyrogram.types.RichDivider`, :obj:`~pyrogram.types.RichQuote`,
    :obj:`~pyrogram.types.RichDetails`, :obj:`~pyrogram.types.RichList`, :obj:`~pyrogram.types.RichCode`,
    :obj:`~pyrogram.types.RichMath` or :obj:`~pyrogram.types.RichButtonRow`.

    Texts of blocks are formatted like message texts: Markdown and HTML by default, or the *parse_mode* of the
    :obj:`~pyrogram.types.InputRichMessage`. A raw :obj:`~pyrogram.raw.base.RichText` can be passed instead.
    """

    def __init__(self):
        super().__init__()

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None
    ) -> "raw.base.PageBlock":
        raise NotImplementedError


async def write_blocks(
    client: "pyrogram.Client",
    blocks: List[Union["RichBlock", "raw.base.PageBlock"]],
    parse_mode: Optional["enums.ParseMode"] = None
) -> List["raw.base.PageBlock"]:
    """Write a list of blocks; raw page blocks are kept as they are."""
    written = []

    for block in blocks or []:
        if isinstance(block, TLObject):
            written.append(block)
        elif isinstance(block, RichBlock):
            written.append(await block.write(client, parse_mode))
        else:
            raise TypeError(f"Expected a RichBlock or a raw page block, got {type(block).__name__}")

    return written
