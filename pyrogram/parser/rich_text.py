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

"""Turn formatted text (text + message entities) into the RichText tree used by rich messages."""

from typing import List, Optional, Tuple, Union

import pyrogram
from pyrogram import enums, raw
from pyrogram.raw.core import TLObject

# Entities that simply wrap their text in a RichText of the same meaning
_WRAPPERS = {
    raw.types.MessageEntityBold: raw.types.TextBold,
    raw.types.MessageEntityItalic: raw.types.TextItalic,
    raw.types.MessageEntityUnderline: raw.types.TextUnderline,
    raw.types.MessageEntityStrike: raw.types.TextStrike,
    raw.types.MessageEntityCode: raw.types.TextFixed,
    raw.types.MessageEntityPre: raw.types.TextFixed,
    raw.types.MessageEntitySpoiler: raw.types.TextSpoiler,
}

_Span = Tuple[int, int, "raw.base.MessageEntity"]  # (start, end, entity), in UTF-16 code units


class _Text:
    """A string addressed in UTF-16 code units, like message entity offsets."""

    def __init__(self, text: str):
        self.data = text.encode("utf-16-le")

    def __len__(self):
        return len(self.data) // 2

    def slice(self, start: int, end: int) -> str:
        return self.data[start * 2:end * 2].decode("utf-16-le", errors="replace")


def _concat(parts: List["raw.base.RichText"]) -> "raw.base.RichText":
    parts = [p for p in parts if not isinstance(p, raw.types.TextEmpty)]

    if not parts:
        return raw.types.TextEmpty()

    return parts[0] if len(parts) == 1 else raw.types.TextConcat(texts=parts)


def _wrap(entity: "raw.base.MessageEntity", inner: "raw.base.RichText", content: str) -> "raw.base.RichText":
    wrapper = _WRAPPERS.get(type(entity))

    if wrapper is not None:
        return wrapper(text=inner)

    if isinstance(entity, raw.types.MessageEntityTextUrl):
        return raw.types.TextUrl(text=inner, url=entity.url, webpage_id=0)

    if isinstance(entity, raw.types.MessageEntityUrl):
        return raw.types.TextUrl(text=inner, url=content, webpage_id=0)

    if isinstance(entity, raw.types.MessageEntityEmail):
        return raw.types.TextEmail(text=inner, email=content)

    if isinstance(entity, raw.types.MessageEntityPhone):
        return raw.types.TextPhone(text=inner, phone=content)

    if isinstance(entity, raw.types.MessageEntityCustomEmoji):
        return raw.types.TextCustomEmoji(document_id=entity.document_id, alt=content)

    user_id = None

    if isinstance(entity, raw.types.MessageEntityMentionName):
        user_id = entity.user_id
    elif isinstance(entity, raw.types.InputMessageEntityMentionName):
        user_id = getattr(entity.user_id, "user_id", None)

    if user_id is not None:
        return raw.types.TextUrl(text=inner, url=f"tg://user?id={user_id}", webpage_id=0)

    # Entities with no rich text counterpart (quotes, hashtags, dates, ...) keep their text unformatted
    return inner


def _build(text: _Text, start: int, end: int, spans: List[_Span]) -> "raw.base.RichText":
    parts = []
    position = start
    i = 0

    while i < len(spans):
        span_start, span_end, entity = spans[i]
        span_start = max(span_start, position)
        span_end = min(span_end, end)

        # Entities inside this one, cut to its end if they overlap it
        children = []
        j = i + 1

        while j < len(spans) and spans[j][0] < span_end:
            child_start, child_end, child = spans[j]
            children.append((child_start, min(child_end, span_end), child))
            j += 1

        if span_end > span_start:
            if span_start > position:
                parts.append(raw.types.TextPlain(text=text.slice(position, span_start)))

            inner = _build(text, span_start, span_end, children)
            parts.append(_wrap(entity, inner, text.slice(span_start, span_end)))
            position = span_end

        i = j

    if position < end:
        parts.append(raw.types.TextPlain(text=text.slice(position, end)))

    return _concat(parts)


def entities_to_rich_text(text: str, entities: Optional[List["raw.base.MessageEntity"]]) -> "raw.base.RichText":
    """Convert a text and its raw message entities into a RichText tree.

    Nested entities become nested rich texts. An entity that overlaps the end of the entity it starts in is cut
    at that end. Entities without a rich text counterpart leave their text unformatted.
    """
    if not text:
        return raw.types.TextEmpty()

    text = _Text(text)
    spans = sorted(
        ((e.offset, e.offset + e.length, e) for e in entities or [] if e.length > 0),
        key=lambda s: (s[0], -s[1])
    )

    return _build(text, 0, len(text), spans)


async def parse_rich_text(
    client: "pyrogram.Client",
    text: Union[str, "raw.base.RichText", None],
    parse_mode: Optional["enums.ParseMode"] = None
) -> "raw.base.RichText":
    """Turn formatted text into a RichText, using the client's text parser.

    A raw RichText is returned as it is. A string is parsed like a message text: with the client's parse mode
    (Markdown and HTML by default) unless *parse_mode* is given.
    """
    if text is None:
        return raw.types.TextEmpty()

    if isinstance(text, TLObject):
        return text

    parsed = await client.parser.parse(str(text), parse_mode)

    return entities_to_rich_text(parsed["message"], parsed["entities"])
