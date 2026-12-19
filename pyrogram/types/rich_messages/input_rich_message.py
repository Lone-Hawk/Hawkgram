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

from typing import Dict, List, Optional, Union

import pyrogram
from pyrogram import enums, raw

from ..object import Object
from .rich_block import MessageFiles, write_blocks


class InputRichMessage(Object):
    """A rich message to send, made of blocks or written in HTML or Markdown.

    Pass exactly one of *blocks*, *html* or *markdown*.

    Parameters:
        blocks (List of :obj:`~pyrogram.types.RichBlock`, *optional*):
            Blocks of the message: headings, paragraphs, photos, videos and other files, collapsible sections,
            quotes, lists, button rows and more.
            Raw :obj:`~pyrogram.raw.base.PageBlock` objects are accepted too, for blocks with no type of their own.

        html (``str``, *optional*):
            The message in Telegram's rich message HTML.

        markdown (``str``, *optional*):
            The message in Telegram's rich message Markdown.

        parse_mode (:obj:`~pyrogram.enums.ParseMode`, *optional*):
            How the texts of *blocks* are formatted. By default they are parsed like message texts, using both
            Markdown and HTML styles.

        is_rtl (``bool``, *optional*):
            Pass True to show the message from right to left.

        disable_auto_links (``bool``, *optional*):
            Pass True to disable automatic detection of links, email addresses and similar entities.

        media (Dict of ``str`` to :obj:`~pyrogram.types.RichBlock`, *optional*):
            Files used in *html* or *markdown*, by a name you choose (letters, digits, "_" and "-"). Refer to them with
            ``tg://photo?id=name``, ``tg://video?id=name``, ``tg://audio?id=name`` or ``tg://document?id=name``.
            The files are blocks such as :obj:`~pyrogram.types.RichPhoto` and :obj:`~pyrogram.types.RichVideo`; their
            captions are ignored, write them in the text instead.
    """

    def __init__(
        self,
        blocks: List[Union["pyrogram.types.RichBlock", "raw.base.PageBlock"]] = None,
        html: str = None,
        markdown: str = None,
        parse_mode: Optional["enums.ParseMode"] = None,
        is_rtl: bool = None,
        disable_auto_links: bool = None,
        media: Dict[str, "pyrogram.types.RichBlock"] = None
    ):
        super().__init__()

        if sum(x is not None for x in (blocks, html, markdown)) != 1:
            raise ValueError("Pass exactly one of blocks, html or markdown")

        if media and blocks is not None:
            raise ValueError("media is for html and markdown only: blocks hold their own files")

        self.blocks = blocks
        self.html = html
        self.markdown = markdown
        self.parse_mode = parse_mode
        self.is_rtl = is_rtl
        self.disable_auto_links = disable_auto_links
        self.media = media

    async def _write_media(
        self,
        client: "pyrogram.Client",
        peer: Optional["raw.base.InputPeer"] = None
    ) -> Optional[List["raw.base.InputRichFile"]]:
        written = []

        for name, block in (self.media or {}).items():
            files = MessageFiles(peer)
            await write_blocks(client, [block], self.parse_mode, files)

            if len(files) != 1:
                raise TypeError(f"{type(block).__name__} can't be used as media: it doesn't show exactly one file")

            if isinstance(files[0], raw.types.InputPhoto):
                written.append(raw.types.InputRichFilePhoto(id=name, photo=files[0]))
            else:
                written.append(raw.types.InputRichFileDocument(id=name, document=files[0]))

        return written or None

    async def write(
        self,
        client: "pyrogram.Client",
        peer: Optional["raw.base.InputPeer"] = None
    ) -> "raw.base.InputRichMessage":
        options = dict(rtl=self.is_rtl or None, noautolink=self.disable_auto_links or None)

        if self.html is not None:
            return raw.types.InputRichMessageHTML(
                html=self.html, files=await self._write_media(client, peer), **options
            )

        if self.markdown is not None:
            return raw.types.InputRichMessageMarkdown(
                markdown=self.markdown, files=await self._write_media(client, peer), **options
            )

        files = MessageFiles(peer)
        blocks = await write_blocks(client, self.blocks, self.parse_mode, files)

        return raw.types.InputRichMessage(
            blocks=blocks,
            photos=[f for f in files if isinstance(f, raw.types.InputPhoto)] or None,
            documents=[f for f in files if isinstance(f, raw.types.InputDocument)] or None,
            **options
        )
