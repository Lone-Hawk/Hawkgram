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

from .rich_block import RichBlock

_ALIGNMENTS = {
    enums.RichBlockAlignment.LEFT: "align_left",
    enums.RichBlockAlignment.CENTER: "align_center",
    enums.RichBlockAlignment.RIGHT: "align_right",
}


class RichButtonRow(RichBlock):
    """A row of buttons inside a rich message, placed between its other blocks.

    Parameters:
        buttons (List of :obj:`~pyrogram.types.RichButton`):
            Buttons of the row.

        alignment (:obj:`~pyrogram.enums.RichBlockAlignment`, *optional*):
            Where to put the buttons, keeping them compact. By default the buttons stretch over the whole width,
            sharing it evenly.
    """

    def __init__(self, buttons: List["pyrogram.types.RichButton"], alignment: "enums.RichBlockAlignment" = None):
        super().__init__()

        self.buttons = buttons
        self.alignment = alignment

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        flag = _ALIGNMENTS.get(self.alignment)

        return raw.types.PageBlockButtonRow(
            buttons=[await button.write(client, parse_mode) for button in self.buttons],
            **({flag: True} if flag else {})
        )
