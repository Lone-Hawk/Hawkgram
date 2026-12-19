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

from typing import BinaryIO, List, Optional, Union

import pyrogram
from pyrogram import enums, raw
from pyrogram.file_id import FileType

from .rich_block import RichBlock, attach_file, get_input_document, write_caption


class RichAnimation(RichBlock):
    """An animation (a GIF or a video without sound) in a rich message. It plays by itself and repeats.

    Parameters:
        animation (``str`` | ``BinaryIO`` | :obj:`~pyrogram.types.Animation`):
            Animation to show.
            Pass a file_id or an Animation object to use an animation that exists on the Telegram servers,
            pass an HTTP URL as a string for Telegram to get an animation from the Internet,
            pass a file path as string to upload a new animation that exists on your local machine, or
            pass a binary file-like object with its attribute ".name" set for in-memory uploads.

        caption (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Caption shown under the animation.

        credit (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Who or what the animation is from, shown with the caption.

        has_spoiler (``bool``, *optional*):
            Pass True if the animation needs to be covered with a spoiler animation.

        duration (``int``, *optional*):
            Duration of the animation in seconds. Like *width*, *height* and *thumb*, it is only used when a new
            animation is uploaded from a file.

        width (``int``, *optional*):
            Animation width.

        height (``int``, *optional*):
            Animation height.

        thumb (``str`` | ``BinaryIO``, *optional*):
            Thumbnail of the animation.
            The thumbnail should be in JPEG format and less than 200 KB in size.
            A thumbnail's width and height should not exceed 320 pixels.
            Thumbnails can't be reused and can be only uploaded as a new file.

    Example:
        .. code-block:: python

            from pyrogram.types import RichAnimation

            await app.send_rich_message("me", blocks=[RichAnimation("cat.gif", caption="A **cat**")])
    """

    def __init__(
        self,
        animation: Union[str, BinaryIO, "pyrogram.types.Animation"],
        caption: Union[str, "raw.base.RichText"] = None,
        credit: Union[str, "raw.base.RichText"] = None,
        has_spoiler: bool = None,
        duration: int = 0,
        width: int = 0,
        height: int = 0,
        thumb: Union[str, BinaryIO] = None
    ):
        super().__init__()

        self.animation = animation
        self.caption = caption
        self.credit = credit
        self.has_spoiler = has_spoiler
        self.duration = duration
        self.width = width
        self.height = height
        self.thumb = thumb

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        animation = await get_input_document(
            client, self.animation, FileType.ANIMATION, "animation.mp4", "video/mp4",
            attributes=[
                raw.types.DocumentAttributeVideo(
                    supports_streaming=True,
                    duration=self.duration,
                    w=self.width,
                    h=self.height
                ),
                raw.types.DocumentAttributeAnimated()
            ],
            thumb=self.thumb,
            nosound_video=True,
            files=files
        )
        attach_file(files, animation)

        # Telegram has no block for animations: they are videos that play by themselves and repeat
        return raw.types.PageBlockVideo(
            video_id=animation.id,
            caption=await write_caption(client, self.caption, self.credit, parse_mode),
            autoplay=True,
            loop=True,
            spoiler=self.has_spoiler or None
        )
