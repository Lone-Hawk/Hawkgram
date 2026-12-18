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

import os
import re
from typing import BinaryIO, List, Optional, Union

import pyrogram
from pyrogram import enums, raw, utils
from pyrogram.file_id import FileType
from pyrogram.parser.rich_text import parse_rich_text

from .rich_block import RichBlock, attach_file, upload_media


class RichVideo(RichBlock):
    """A video in a rich message.

    Parameters:
        video (``str`` | ``BinaryIO``):
            Video to show.
            Pass a file_id as string to use a video that exists on the Telegram servers,
            pass an HTTP URL as a string for Telegram to get a video from the Internet,
            pass a file path as string to upload a new video that exists on your local machine, or
            pass a binary file-like object with its attribute ".name" set for in-memory uploads.

        caption (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Caption shown under the video.

        credit (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Who or what the video is from, shown with the caption.

        has_spoiler (``bool``, *optional*):
            Pass True if the video needs to be covered with a spoiler animation.

        duration (``int``, *optional*):
            Duration of the video in seconds. Like *width*, *height* and *thumb*, it is only used when a new video is
            uploaded from a file.

        width (``int``, *optional*):
            Video width.

        height (``int``, *optional*):
            Video height.

        thumb (``str`` | ``BinaryIO``, *optional*):
            Thumbnail of the video.
            The thumbnail should be in JPEG format and less than 200 KB in size.
            A thumbnail's width and height should not exceed 320 pixels.
            Thumbnails can't be reused and can be only uploaded as a new file.

    Example:
        .. code-block:: python

            from pyrogram.types import RichHeading, RichVideo

            await app.send_rich_message("me", blocks=[
                RichHeading("Trip"),
                RichVideo("beach.mp4", caption="The **beach**", duration=12, width=1280, height=720)
            ])
    """

    def __init__(
        self,
        video: Union[str, BinaryIO],
        caption: Union[str, "raw.base.RichText"] = None,
        credit: Union[str, "raw.base.RichText"] = None,
        has_spoiler: bool = None,
        duration: int = 0,
        width: int = 0,
        height: int = 0,
        thumb: Union[str, BinaryIO] = None
    ):
        super().__init__()

        self.video = video
        self.caption = caption
        self.credit = credit
        self.has_spoiler = has_spoiler
        self.duration = duration
        self.width = width
        self.height = height
        self.thumb = thumb

    async def _get_input_document(self, client: "pyrogram.Client") -> "raw.types.InputDocument":
        """Get the video as one that is already on the Telegram servers, uploading it first if it isn't."""
        if isinstance(self.video, str) and not os.path.isfile(self.video):
            if not re.match("^https?://", self.video):
                return utils.get_input_media_from_file_id(self.video, FileType.VIDEO).id

            media = raw.types.InputMediaDocumentExternal(url=self.video)
        else:
            path = self.video if isinstance(self.video, str) else getattr(self.video, "name", "video.mp4")
            file_name = os.path.basename(path)

            media = raw.types.InputMediaUploadedDocument(
                file=await client.save_file(self.video),
                thumb=await client.save_file(self.thumb),
                mime_type=client.guess_mime_type(file_name) or "video/mp4",
                attributes=[
                    raw.types.DocumentAttributeVideo(
                        supports_streaming=True,
                        duration=self.duration,
                        w=self.width,
                        h=self.height
                    ),
                    raw.types.DocumentAttributeFilename(file_name=file_name)
                ]
            )

        document = (await upload_media(client, media)).document

        return raw.types.InputDocument(
            id=document.id,
            access_hash=document.access_hash,
            file_reference=document.file_reference
        )

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        video = await self._get_input_document(client)
        attach_file(files, video)

        return raw.types.PageBlockVideo(
            video_id=video.id,
            caption=raw.types.PageCaption(
                text=await parse_rich_text(client, self.caption, parse_mode),
                credit=await parse_rich_text(client, self.credit, parse_mode)
            ),
            spoiler=self.has_spoiler or None
        )
