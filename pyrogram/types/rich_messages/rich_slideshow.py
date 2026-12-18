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

from .rich_block import RichBlock, write_blocks, write_caption


class RichSlideshow(RichBlock):
    """Photos and videos shown one at a time, as a slideshow, in a rich message.

    Parameters:
        blocks (List of :obj:`~pyrogram.types.RichBlock`):
            Photos and videos of the slideshow: :obj:`~pyrogram.types.RichPhoto` and :obj:`~pyrogram.types.RichVideo`.

        caption (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Caption shown under the slideshow.

        credit (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Who or what the slideshow is from, shown with the caption.

    Example:
        .. code-block:: python

            from pyrogram.types import RichSlideshow, RichPhoto, RichVideo

            await app.send_rich_message("me", blocks=[
                RichSlideshow([RichPhoto("a.jpg"), RichPhoto("b.jpg"), RichVideo("c.mp4")], caption="Our **trip**")
            ])
    """

    def __init__(
        self,
        blocks: List["RichBlock"],
        caption: Union[str, "raw.base.RichText"] = None,
        credit: Union[str, "raw.base.RichText"] = None
    ):
        super().__init__()

        self.blocks = blocks
        self.caption = caption
        self.credit = credit

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        return raw.types.PageBlockSlideshow(
            items=await write_blocks(client, self.blocks, parse_mode, files),
            caption=await write_caption(client, self.caption, self.credit, parse_mode)
        )
