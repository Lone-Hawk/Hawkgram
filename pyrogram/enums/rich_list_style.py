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

from .auto_name import AutoName


class RichListStyle(AutoName):
    """Numbering of an ordered list of a rich message, used in :obj:`~pyrogram.types.RichList` and
    :obj:`~pyrogram.types.RichListItem`."""

    DECIMAL = "1"
    "Numbers: 1, 2, 3"

    LOWER_ALPHA = "a"
    "Lowercase letters: a, b, c"

    UPPER_ALPHA = "A"
    "Uppercase letters: A, B, C"

    LOWER_ROMAN = "i"
    "Lowercase Roman numerals: i, ii, iii"

    UPPER_ROMAN = "I"
    "Uppercase Roman numerals: I, II, III"
