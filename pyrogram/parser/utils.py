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
from copy import copy
from struct import unpack

# SMP = Supplementary Multilingual Plane: https://en.wikipedia.org/wiki/Plane_(Unicode)#Overview
SMP_RE = re.compile(r"[\U00010000-\U0010FFFF]")


def add_surrogates(text):
    # Replace each SMP code point with a surrogate pair
    return SMP_RE.sub(
        lambda match:  # Split SMP in two surrogates
        "".join(chr(i) for i in unpack("<HH", match.group().encode("utf-16le"))),
        text
    )


def remove_surrogates(text):
    # Replace each surrogate pair with a SMP code point
    return text.encode("utf-16", "surrogatepass").decode("utf-16")


def replace_once(source: str, old: str, new: str, start: int):
    return source[:start] + source[start:].replace(old, new, 1)


def within_surrogate(text: str, index: int) -> bool:
    """Whether *index* is in the middle of a surrogate pair, i.e. of a character like an emoji"""
    return (
        0 < index < len(text)
        and "\ud800" <= text[index - 1] <= "\udbff"
        and "\udc00" <= text[index] <= "\udfff"
    )


def keep_characters_whole(text: str, entities: list) -> list:
    """Widen the entities that start or end in the middle of a character, which can't be split to add markup there.

    Takes a text from :func:`add_surrogates`. The given entities aren't changed.
    """
    whole = []

    for entity in entities or []:
        start = entity.offset
        end = start + entity.length

        if within_surrogate(text, start):
            start -= 1

        if within_surrogate(text, end):
            end += 1

        if (start, end) != (entity.offset, entity.offset + entity.length):
            entity = copy(entity)
            entity.offset, entity.length = start, end - start

        whole.append(entity)

    # The outer ones first. One that was widened may now be inside another, or around it
    return sorted(whole, key=lambda e: (e.offset, -e.length))
