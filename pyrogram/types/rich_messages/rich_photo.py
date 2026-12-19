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

from .rich_block import RichBlock, attach_file, upload_media, write_caption


class RichPhoto(RichBlock):
    """A photo in a rich message.

    Parameters:
        photo (``str`` | ``BinaryIO`` | :obj:`~pyrogram.types.Photo`):
            Photo to show.
            Pass a file_id or a Photo object to use a photo that exists on the Telegram servers,
            pass an HTTP URL as a string for Telegram to get a photo from the Internet,
            pass a file path as string to upload a new photo that exists on your local machine, or
            pass a binary file-like object with its attribute ".name" set for in-memory uploads.

        caption (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Caption shown under the photo.

        credit (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Who or what the photo is from, shown with the caption.

        has_spoiler (``bool``, *optional*):
            Pass True if the photo needs to be covered with a spoiler animation.

    Example:
        .. code-block:: python

            from pyrogram.types import RichHeading, RichPhoto

            await app.send_rich_message("me", blocks=[
                RichHeading("Trip"),
                RichPhoto("beach.jpg", caption="The **beach**", credit="Ana")
            ])
    """

    def __init__(
        self,
        photo: Union[str, BinaryIO, "pyrogram.types.Photo"],
        caption: Union[str, "raw.base.RichText"] = None,
        credit: Union[str, "raw.base.RichText"] = None,
        has_spoiler: bool = None
    ):
        super().__init__()

        self.photo = photo
        self.caption = caption
        self.credit = credit
        self.has_spoiler = has_spoiler

    async def _get_input_photo(
        self,
        client: "pyrogram.Client",
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.types.InputPhoto":
        """Get the photo as one that is already on the Telegram servers, uploading it first if it isn't."""
        photo = getattr(self.photo, "file_id", self.photo)

        if isinstance(photo, str) and not os.path.isfile(photo):
            if not re.match("^https?://", photo):
                return utils.get_input_media_from_file_id(photo, FileType.PHOTO).id

            media = raw.types.InputMediaPhotoExternal(url=photo)
        else:
            media = raw.types.InputMediaUploadedPhoto(file=await client.save_file(photo))

        photo = (await upload_media(client, media, files)).photo

        return raw.types.InputPhoto(id=photo.id, access_hash=photo.access_hash, file_reference=photo.file_reference)

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        photo = await self._get_input_photo(client, files)
        attach_file(files, photo)

        return raw.types.PageBlockPhoto(
            photo_id=photo.id,
            caption=await write_caption(client, self.caption, self.credit, parse_mode),
            spoiler=self.has_spoiler or None
        )
