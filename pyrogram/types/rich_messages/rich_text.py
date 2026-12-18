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

from typing import Optional, Union

import pyrogram
from pyrogram import enums, raw
from pyrogram.parser.rich_text import parse_rich_text

from ..object import Object

_STYLES = {
    enums.RichTextStyle.SUBSCRIPT: raw.types.TextSubscript,
    enums.RichTextStyle.SUPERSCRIPT: raw.types.TextSuperscript,
    enums.RichTextStyle.MARKED: raw.types.TextMarked,
}


class RichText(Object):
    """A piece of text in a rich message, with a style that Markdown and HTML can't express in blocks or with its own
    parse mode.

    Use it wherever a block takes a text, alone or in a list with strings and other pieces.

    Parameters:
        text (``str`` | :obj:`~pyrogram.raw.base.RichText` | List of pieces):
            The text. It can have the usual Markdown and HTML formatting.

        style (:obj:`~pyrogram.enums.RichTextStyle`, *optional*):
            Subscript, superscript or marked.

        anchor (``str``, *optional*):
            Name of this text, to link to it from the same message with ``[text](#name)``. Useful for footnotes.

        parse_mode (:obj:`~pyrogram.enums.ParseMode`, *optional*):
            How this text is formatted, if not like the rest of the message. Pass
            :obj:`~pyrogram.enums.ParseMode.DISABLED` for a text written by someone else, such as a user's name, so
            that marks in it don't format the message.

    Example:
        .. code-block:: python

            from pyrogram.enums import RichTextStyle
            from pyrogram.types import RichParagraph, RichText

            # H2O with a small 2
            RichParagraph(["H", RichText("2", RichTextStyle.SUBSCRIPT), "O is **water**"])
    """

    def __init__(
        self,
        text: Union[str, list, "raw.base.RichText"],
        style: Optional["enums.RichTextStyle"] = None,
        anchor: str = None,
        parse_mode: Optional["enums.ParseMode"] = None
    ):
        super().__init__()

        self.text = text
        self.style = style
        self.anchor = anchor
        self.parse_mode = parse_mode

    async def write_inline(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None
    ) -> "raw.base.RichText":
        text = await parse_rich_text(client, self.text, self.parse_mode or parse_mode, keep_spaces=True)

        if self.style is not None:
            text = _STYLES[self.style](text=text)

        if self.anchor is not None:
            text = raw.types.TextAnchor(text=text, name=self.anchor)

        return text
