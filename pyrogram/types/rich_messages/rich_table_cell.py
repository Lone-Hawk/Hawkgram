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

_HORIZONTAL = {
    enums.RichBlockAlignment.CENTER: "align_center",
    enums.RichBlockAlignment.RIGHT: "align_right",
}

_VERTICAL = {
    enums.RichVerticalAlignment.MIDDLE: "valign_middle",
    enums.RichVerticalAlignment.BOTTOM: "valign_bottom",
}


class RichTableCell(Object):
    """A cell of a :obj:`~pyrogram.types.RichTable`.

    Parameters:
        text (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Text of the cell. A cell without text is invisible.

        is_header (``bool``, *optional*):
            Pass True for a header cell.

        colspan (``int``, *optional*):
            Number of columns the cell covers. Defaults to 1.

        rowspan (``int``, *optional*):
            Number of rows the cell covers. Defaults to 1.

        alignment (:obj:`~pyrogram.enums.RichBlockAlignment`, *optional*):
            Horizontal alignment of the text. Defaults to the left.

        vertical_alignment (:obj:`~pyrogram.enums.RichVerticalAlignment`, *optional*):
            Vertical alignment of the text. Defaults to the top.
    """

    def __init__(
        self,
        text: Union[str, "raw.base.RichText"] = None,
        is_header: bool = None,
        colspan: int = 1,
        rowspan: int = 1,
        alignment: Optional["enums.RichBlockAlignment"] = None,
        vertical_alignment: Optional["enums.RichVerticalAlignment"] = None
    ):
        super().__init__()

        self.text = text
        self.is_header = is_header
        self.colspan = colspan
        self.rowspan = rowspan
        self.alignment = alignment
        self.vertical_alignment = vertical_alignment

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        is_header: bool = False
    ) -> "raw.types.PageTableCell":
        text = await parse_rich_text(client, self.text, parse_mode)
        flags = (_HORIZONTAL.get(self.alignment), _VERTICAL.get(self.vertical_alignment))

        return raw.types.PageTableCell(
            text=None if isinstance(text, raw.types.TextEmpty) else text,
            header=self.is_header or is_header or None,
            colspan=self.colspan if self.colspan != 1 else None,
            rowspan=self.rowspan if self.rowspan != 1 else None,
            **{flag: True for flag in flags if flag}
        )
