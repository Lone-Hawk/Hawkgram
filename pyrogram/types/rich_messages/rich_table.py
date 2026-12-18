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

from typing import List, Optional, Union

import pyrogram
from pyrogram import enums, raw
from pyrogram.parser.rich_text import parse_rich_text

from .rich_block import RichBlock
from .rich_table_cell import RichTableCell


class RichTable(RichBlock):
    """A table in a rich message.

    Parameters:
        rows (List of List of ``str`` | :obj:`~pyrogram.types.RichTableCell` | :obj:`~pyrogram.raw.base.RichText`):
            Rows of the table, each a list of cells; up to 20 columns. A cell is a text, or a
            :obj:`~pyrogram.types.RichTableCell` to align it or to make it cover several columns or rows.

        title (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Title of the table.

        has_header (``bool``, *optional*):
            Pass True to make the first row a header.

        is_bordered (``bool``, *optional*):
            Pass True to show borders.

        is_striped (``bool``, *optional*):
            Pass True to give every other row a different background.

        is_compact (``bool``, *optional*):
            Pass True for less space inside the cells.

    Example:
        .. code-block:: python

            from pyrogram.types import RichTable

            await app.send_rich_message("me", blocks=[
                RichTable([["Movie", "Year"], ["**Avatar**", 2009], ["**Titanic**", 1997]], has_header=True)
            ])
    """

    def __init__(
        self,
        rows: List[List[Union[str, "RichTableCell", "raw.base.RichText"]]],
        title: Union[str, "raw.base.RichText"] = None,
        has_header: bool = None,
        is_bordered: bool = None,
        is_striped: bool = None,
        is_compact: bool = None
    ):
        super().__init__()

        self.rows = rows
        self.title = title
        self.has_header = has_header
        self.is_bordered = is_bordered
        self.is_striped = is_striped
        self.is_compact = is_compact

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        rows = []

        for i, row in enumerate(self.rows):
            is_header = bool(self.has_header) and i == 0
            cells = [cell if isinstance(cell, RichTableCell) else RichTableCell(cell) for cell in row]
            rows.append(raw.types.PageTableRow(
                cells=[await cell.write(client, parse_mode, is_header) for cell in cells]
            ))

        return raw.types.PageBlockTable(
            title=await parse_rich_text(client, self.title, parse_mode),
            rows=rows,
            bordered=self.is_bordered or None,
            striped=self.is_striped or None,
            compact=self.is_compact or None
        )
