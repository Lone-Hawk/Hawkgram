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
from pyrogram.raw.core import TLObject

from ..object import Object


class RichBlock(Object):
    """Base class of the blocks of a rich message to send.

    Use one of its subclasses: :obj:`~pyrogram.types.RichHeading`, :obj:`~pyrogram.types.RichParagraph`,
    :obj:`~pyrogram.types.RichFooter`, :obj:`~pyrogram.types.RichDivider`, :obj:`~pyrogram.types.RichQuote`,
    :obj:`~pyrogram.types.RichDetails`, :obj:`~pyrogram.types.RichList`, :obj:`~pyrogram.types.RichCode`,
    :obj:`~pyrogram.types.RichMath`, :obj:`~pyrogram.types.RichPhoto`, :obj:`~pyrogram.types.RichVideo`,
    :obj:`~pyrogram.types.RichAnimation`, :obj:`~pyrogram.types.RichAudio`, :obj:`~pyrogram.types.RichVoice`,
    :obj:`~pyrogram.types.RichDocument`, :obj:`~pyrogram.types.RichCollage`, :obj:`~pyrogram.types.RichSlideshow`,
    :obj:`~pyrogram.types.RichTable`, :obj:`~pyrogram.types.RichMap`, :obj:`~pyrogram.types.RichPullQuote`,
    :obj:`~pyrogram.types.RichAnchor`, :obj:`~pyrogram.types.RichThinking` or :obj:`~pyrogram.types.RichButtonRow`.

    Texts of blocks are formatted like message texts: Markdown and HTML by default, or the *parse_mode* of the
    :obj:`~pyrogram.types.InputRichMessage`. Instead of a string, a text can be a :obj:`~pyrogram.types.RichText`, a
    :obj:`~pyrogram.types.RichDate`, a :obj:`~pyrogram.types.RichButton`, a :obj:`~pyrogram.types.RichMath`, a raw
    :obj:`~pyrogram.raw.base.RichText`, or a list of strings and these, joined into one text.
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


class MessageFiles(list):
    """The files of a message, collected while its blocks are written.

    *peer* is the chat the message goes to, if it's known: new files are uploaded for it.
    """

    def __init__(self, peer: Optional["raw.base.InputPeer"] = None):
        super().__init__()

        self.peer = peer


async def write_blocks(
    client: "pyrogram.Client",
    blocks: List[Union["RichBlock", "raw.base.PageBlock"]],
    parse_mode: Optional["enums.ParseMode"] = None,
    files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
) -> List["raw.base.PageBlock"]:
    """Write a list of blocks; raw page blocks are kept as they are.

    A page block only holds the ID of its photo or file. The files themselves are added to *files*, however deep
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


async def upload_media(
    client: "pyrogram.Client",
    media: "raw.base.InputMedia",
    files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
) -> "raw.base.MessageMedia":
    """Put the media of a block on the Telegram servers, without sending it."""
    # Telegram's docs allow bots to pass InputPeerEmpty here, but it answers PEER_ID_INVALID
    peer = getattr(files, "peer", None) or raw.types.InputPeerSelf()

    return await client.invoke(raw.functions.messages.UploadMedia(peer=peer, media=media))


async def get_input_document(
    client: "pyrogram.Client",
    file: Union[str, BinaryIO],
    file_type: "FileType",
    default_name: str,
    default_mime_type: str,
    attributes: List["raw.base.DocumentAttribute"],
    thumb: Union[str, BinaryIO] = None,
    files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None,
    **options
) -> "raw.types.InputDocument":
    """Get the file of a block as one that is already on the Telegram servers, uploading it first if it isn't.

    *file* is a file_id of the given type, an object that has one (such as Video), an HTTP URL, a local path or a file
    object. Everything after *file_type* only describes a new upload.
    """
    file = getattr(file, "file_id", file)

    if isinstance(file, str) and not os.path.isfile(file):
        if not re.match("^https?://", file):
            return utils.get_input_media_from_file_id(file, file_type).id

        media = raw.types.InputMediaDocumentExternal(url=file)
    else:
        file_name = os.path.basename(file if isinstance(file, str) else getattr(file, "name", default_name))

        media = raw.types.InputMediaUploadedDocument(
            file=await client.save_file(file),
            thumb=await client.save_file(thumb),
            mime_type=client.guess_mime_type(file_name) or default_mime_type,
            attributes=[*attributes, raw.types.DocumentAttributeFilename(file_name=file_name)],
            **options
        )

    document = (await upload_media(client, media, files)).document

    return raw.types.InputDocument(
        id=document.id,
        access_hash=document.access_hash,
        file_reference=document.file_reference
    )


async def write_caption(
    client: "pyrogram.Client",
    caption: Union[str, "raw.base.RichText", None],
    credit: Union[str, "raw.base.RichText", None],
    parse_mode: Optional["enums.ParseMode"] = None
) -> "raw.types.PageCaption":
    return raw.types.PageCaption(
        text=await parse_rich_text(client, caption, parse_mode),
        credit=await parse_rich_text(client, credit, parse_mode)
    )


def attach_file(
    files: Optional[List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]]],
    file: Union["raw.base.InputPhoto", "raw.base.InputDocument"]
):
    """Add the file of a block to the files of the message, once even if several blocks show it."""
    if files is not None and all((type(file), file.id) != (type(other), other.id) for other in files):
        files.append(file)
