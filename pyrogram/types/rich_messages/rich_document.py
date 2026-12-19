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


class RichDocument(RichBlock):
    """A file of any kind in a rich message.

    A file you upload stays a file, even if it holds a photo, video or music.

    Parameters:
        document (``str`` | ``BinaryIO`` | :obj:`~pyrogram.types.Document`):
            File to show.
            Pass a file_id or a Document object to use a file that exists on the Telegram servers,
            pass an HTTP URL as a string for Telegram to get a file from the Internet,
            pass a file path as string to upload a new file that exists on your local machine, or
            pass a binary file-like object with its attribute ".name" set for in-memory uploads.

        caption (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Caption shown under the file.

        credit (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Who or what the file is from, shown with the caption.

        thumb (``str`` | ``BinaryIO``, *optional*):
            Thumbnail of the file.
            The thumbnail should be in JPEG format and less than 200 KB in size.
            A thumbnail's width and height should not exceed 320 pixels.
            Thumbnails can't be reused and can be only uploaded as a new file.
            Only used when a new file is uploaded.

    Example:
        .. code-block:: python

            from pyrogram.types import RichDocument

            await app.send_rich_message("me", blocks=[RichDocument("report.pdf", caption="The **report**")])
    """

    def __init__(
        self,
        document: Union[str, BinaryIO, "pyrogram.types.Document"],
        caption: Union[str, "raw.base.RichText"] = None,
        credit: Union[str, "raw.base.RichText"] = None,
        thumb: Union[str, BinaryIO] = None
    ):
        super().__init__()

        self.document = document
        self.caption = caption
        self.credit = credit
        self.thumb = thumb

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        document = await get_input_document(
            client, self.document, FileType.DOCUMENT, "document", "application/octet-stream",
            attributes=[],
            thumb=self.thumb,
            force_file=True,
            files=files
        )
        attach_file(files, document)

        return raw.types.PageBlockDocument(
            document_id=document.id,
            caption=await write_caption(client, self.caption, self.credit, parse_mode)
        )
