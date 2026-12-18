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

import re
from datetime import datetime
from typing import Optional, Union

import pyrogram
from pyrogram import enums, raw, utils
from pyrogram.parser.rich_text import parse_rich_text

from ..object import Object

_FORMATS = {
    "r": "relative",
    "w": "day_of_week",
    "d": "short_date",
    "D": "long_date",
    "t": "short_time",
    "T": "long_time",
}


class RichDate(Object):
    """A date and time in a text of a rich message, shown in the language and time zone of whoever reads it.

    Use it wherever a block takes a text, alone or in a list with strings and other pieces.

    Parameters:
        text (``str`` | :obj:`~pyrogram.raw.base.RichText`):
            Text shown by apps that can't format the date.

        date (:py:obj:`~datetime.datetime`):
            The date and time.

        format (``str``, *optional*):
            What to show: "r" for the time relative to now, or any of "w" (day of the week), "d" or "D" (short or long
            date) and "t" or "T" (short or long time), in this order. For example "wDT".
            By default the text is shown as it is.
    """

    def __init__(self, text: Union[str, "raw.base.RichText"], date: datetime, format: str = ""):
        super().__init__()

        if not re.fullmatch("r|w?[dD]?[tT]?", format):
            raise ValueError('format must be "r" or made of "w", "d" or "D", and "t" or "T", in this order')

        self.text = text
        self.date = date
        self.format = format

    async def write_inline(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None
    ) -> "raw.base.RichText":
        return raw.types.TextDate(
            text=await parse_rich_text(client, self.text, parse_mode),
            date=utils.datetime_to_timestamp(self.date),
            **{_FORMATS[letter]: True for letter in self.format}
        )
