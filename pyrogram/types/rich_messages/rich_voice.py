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


class RichVoice(RichBlock):
    """A voice message in a rich message.

    Parameters:
        voice (``str`` | ``BinaryIO`` | :obj:`~pyrogram.types.Voice`):
            Voice message to show.
            Pass a file_id or a Voice object to use a voice message that exists on the Telegram servers,
            pass an HTTP URL as a string for Telegram to get a voice message from the Internet,
            pass a file path as string to upload a new voice message that exists on your local machine, or
            pass a binary file-like object with its attribute ".name" set for in-memory uploads.
            New voice messages should be OGG files encoded with OPUS.

        caption (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Caption shown under the voice message.

        credit (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Who or what the voice message is from, shown with the caption.

        duration (``int``, *optional*):
            Duration of the voice message in seconds. Only used when a new voice message is uploaded from a file.
    """

    def __init__(
        self,
        voice: Union[str, BinaryIO, "pyrogram.types.Voice"],
        caption: Union[str, "raw.base.RichText"] = None,
        credit: Union[str, "raw.base.RichText"] = None,
        duration: int = 0
    ):
        super().__init__()

        self.voice = voice
        self.caption = caption
        self.credit = credit
        self.duration = duration

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        voice = await get_input_document(
            client, self.voice, FileType.VOICE, "voice.ogg", "audio/ogg",
            attributes=[raw.types.DocumentAttributeAudio(duration=self.duration, voice=True)],
            files=files
        )
        attach_file(files, voice)

        return raw.types.PageBlockAudio(
            audio_id=voice.id,
            caption=await write_caption(client, self.caption, self.credit, parse_mode)
        )
