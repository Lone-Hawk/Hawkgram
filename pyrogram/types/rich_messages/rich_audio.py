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


class RichAudio(RichBlock):
    """An audio file, shown as music, in a rich message.

    Parameters:
        audio (``str`` | ``BinaryIO`` | :obj:`~pyrogram.types.Audio`):
            Audio file to show.
            Pass a file_id or an Audio object to use an audio file that exists on the Telegram servers,
            pass an HTTP URL as a string for Telegram to get an audio file from the Internet,
            pass a file path as string to upload a new audio file that exists on your local machine, or
            pass a binary file-like object with its attribute ".name" set for in-memory uploads.

        caption (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Caption shown under the audio file.

        credit (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Who or what the audio file is from, shown with the caption.

        duration (``int``, *optional*):
            Duration of the audio file in seconds. Like *performer*, *title* and *thumb*, it is only used when a new
            audio file is uploaded from a file.

        performer (``str``, *optional*):
            Performer.

        title (``str``, *optional*):
            Track name.

        thumb (``str`` | ``BinaryIO``, *optional*):
            Thumbnail of the music file album cover.
            The thumbnail should be in JPEG format and less than 200 KB in size.
            A thumbnail's width and height should not exceed 320 pixels.
            Thumbnails can't be reused and can be only uploaded as a new file.

    Example:
        .. code-block:: python

            from pyrogram.types import RichAudio

            await app.send_rich_message("me", blocks=[
                RichAudio("song.mp3", performer="Ana", title="Song", duration=200)
            ])
    """

    def __init__(
        self,
        audio: Union[str, BinaryIO, "pyrogram.types.Audio"],
        caption: Union[str, "raw.base.RichText"] = None,
        credit: Union[str, "raw.base.RichText"] = None,
        duration: int = 0,
        performer: str = None,
        title: str = None,
        thumb: Union[str, BinaryIO] = None
    ):
        super().__init__()

        self.audio = audio
        self.caption = caption
        self.credit = credit
        self.duration = duration
        self.performer = performer
        self.title = title
        self.thumb = thumb

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        audio = await get_input_document(
            client, self.audio, FileType.AUDIO, "audio.mp3", "audio/mpeg",
            attributes=[
                raw.types.DocumentAttributeAudio(
                    duration=self.duration,
                    performer=self.performer,
                    title=self.title
                )
            ],
            thumb=self.thumb,
            files=files
        )
        attach_file(files, audio)

        return raw.types.PageBlockAudio(
            audio_id=audio.id,
            caption=await write_caption(client, self.caption, self.credit, parse_mode)
        )
