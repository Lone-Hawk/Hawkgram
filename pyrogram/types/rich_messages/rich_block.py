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
    :obj:`~pyrogram.types.RichMath`, :obj:`~pyrogram.types.RichPhoto`, :obj:`~pyrogram.types.RichVideo` or
    :obj:`~pyrogram.types.RichButtonRow`.

    Texts of blocks are formatted like message texts: Markdown and HTML by default, or the *parse_mode* of the
    :obj:`~pyrogram.types.InputRichMessage`. A raw :obj:`~pyrogram.raw.base.RichText` can be passed instead.
    """

    def __init__(self):
        super().__init__()

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        raise NotImplementedError


async def write_blocks(
    client: "pyrogram.Client",
    blocks: List[Union["RichBlock", "raw.base.PageBlock"]],
    parse_mode: Optional["enums.ParseMode"] = None,
    files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
) -> List["raw.base.PageBlock"]:
    """Write a list of blocks; raw page blocks are kept as they are.

    A page block only holds the ID of its photo or video. The files themselves are added to *files*, however deep
    their block is, and must be sent along with the blocks.
    """
    written = []

    for block in blocks or []:
        if isinstance(block, TLObject):
            written.append(block)
        elif isinstance(block, RichBlock):
            written.append(await block.write(client, parse_mode, files))
        else:
            raise TypeError(f"Expected a RichBlock or a raw page block, got {type(block).__name__}")

    return written


async def upload_media(client: "pyrogram.Client", media: "raw.base.InputMedia") -> "raw.base.MessageMedia":
    """Put the media of a block on the Telegram servers, without sending it to a chat."""
    # Telegram expects an empty peer from bots and the own account from users
    is_bot = getattr(client.me, "is_bot", False)

    return await client.invoke(
        raw.functions.messages.UploadMedia(
            peer=raw.types.InputPeerEmpty() if is_bot else raw.types.InputPeerSelf(),
            media=media
        )
    )


def attach_file(
    files: Optional[List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]]],
    file: Union["raw.base.InputPhoto", "raw.base.InputDocument"]
):
    """Add the file of a block to the files of the message, once even if several blocks show it."""
    if files is not None and all((type(file), file.id) != (type(other), other.id) for other in files):
        files.append(file)
