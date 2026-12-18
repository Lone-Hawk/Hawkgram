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

"""Turn formatted text (text + message entities) into the RichText tree used by rich messages, and back."""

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

# The other way round, with the entities that only Telegram adds
_ENTITIES = {
    raw.types.TextBold: raw.types.MessageEntityBold,
    raw.types.TextItalic: raw.types.MessageEntityItalic,
    raw.types.TextUnderline: raw.types.MessageEntityUnderline,
    raw.types.TextStrike: raw.types.MessageEntityStrike,
    raw.types.TextFixed: raw.types.MessageEntityCode,
    raw.types.TextSpoiler: raw.types.MessageEntitySpoiler,
    raw.types.TextMention: raw.types.MessageEntityMention,
    raw.types.TextHashtag: raw.types.MessageEntityHashtag,
    raw.types.TextCashtag: raw.types.MessageEntityCashtag,
    raw.types.TextBotCommand: raw.types.MessageEntityBotCommand,
    raw.types.TextAutoUrl: raw.types.MessageEntityUrl,
    raw.types.TextAutoEmail: raw.types.MessageEntityEmail,
    raw.types.TextAutoPhone: raw.types.MessageEntityPhone,
    raw.types.TextBankCard: raw.types.MessageEntityBankCard,
    raw.types.TextTonAddress: raw.types.MessageEntityTonAddress,
}

_DATE_FLAGS = ("relative", "short_time", "long_time", "short_date", "long_date", "day_of_week")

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
    flat = []

    for part in parts:
        flat.extend(part.texts if isinstance(part, raw.types.TextConcat) else [part])

    parts = [p for p in flat if not isinstance(p, raw.types.TextEmpty)]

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


def _to_entity(rich_text: "raw.base.RichText", offset: int, length: int) -> Optional["raw.base.MessageEntity"]:
    """The message entity that says the same as a RichText, or None if there isn't one."""
    place = dict(offset=offset, length=length)
    kind = _ENTITIES.get(type(rich_text))

    if kind is not None:
        return kind(**place)

    if isinstance(rich_text, raw.types.TextCustomEmoji):
        return raw.types.MessageEntityCustomEmoji(document_id=rich_text.document_id, **place)

    if isinstance(rich_text, raw.types.TextDate):
        flags = {name: getattr(rich_text, name) or None for name in _DATE_FLAGS}
        return raw.types.MessageEntityFormattedDate(date=rich_text.date, **flags, **place)

    if isinstance(rich_text, raw.types.TextUrl):
        url = rich_text.url
    elif isinstance(rich_text, raw.types.TextEmail):
        url = f"mailto:{rich_text.email}"
    elif isinstance(rich_text, raw.types.TextPhone):
        url = f"tel:{rich_text.phone}"
    elif isinstance(rich_text, raw.types.TextMentionName):
        url = f"tg://user?id={rich_text.user_id}"
    else:
        return None

    return raw.types.MessageEntityTextUrl(url=url, **place)


def rich_text_to_entities(rich_text: "raw.base.RichText") -> Tuple[str, List["raw.base.MessageEntity"]]:
    """Convert a RichText tree into its plain text and the message entities of that text.

    Formatting without a message entity (subscript, marked, anchors, buttons, ...) leaves its text unformatted.
    """
    parts = []
    entities = []

    def walk(node, offset: int) -> int:
        """Add a node that starts at the given offset and return the offset of its end, in UTF-16 code units."""
        if isinstance(node, raw.types.TextConcat):
            for text in node.texts:
                offset = walk(text, offset)

            return offset

        # Outer entities go before the ones inside them
        index = len(entities)

        if isinstance(node, (raw.types.TextPlain, raw.types.TextCustomEmoji, raw.types.TextMath)):
            content = getattr(node, "text", None) or getattr(node, "alt", None) or getattr(node, "source", None) or ""
            parts.append(content)
            end = offset + len(_Text(content))
        else:
            # Every other RichText wraps its content in "text", except the ones without any
            inner = getattr(node, "text", None)
            end = walk(inner, offset) if inner is not None else offset

        entity = _to_entity(node, offset, end - offset) if end > offset else None

        if entity is not None:
            entities.insert(index, entity)

        return end

    walk(rich_text, 0)

    return "".join(parts), entities


async def parse_rich_text(
    client: "pyrogram.Client",
    text: Union[str, "raw.base.RichText", "pyrogram.types.RichText", list, None],
    parse_mode: Optional["enums.ParseMode"] = None,
    keep_spaces: bool = False
) -> "raw.base.RichText":
    """Turn formatted text into a RichText, using the client's text parser.

    A raw RichText is returned as it is. A string is parsed like a message text: with the client's parse mode
    (Markdown and HTML by default) unless *parse_mode* is given. A list is a text made of several pieces: strings and
    objects that can be part of a text, such as RichText, RichDate, RichButton and RichMath.

    The text parser removes the spaces around a text. *keep_spaces* keeps them, for a text that is part of another.
    """
    if text is None:
        return raw.types.TextEmpty()

    if isinstance(text, TLObject):
        return text

    if isinstance(text, (list, tuple)):
        return _concat([await parse_rich_text(client, piece, parse_mode, keep_spaces=True) for piece in text])

    # A text of a received rich message: send exactly what was received
    if getattr(text, "rich_text", None) is not None:
        return text.rich_text

    if hasattr(text, "write_inline"):
        return await text.write_inline(client, parse_mode)

    if hasattr(text, "write"):
        raise TypeError(f"{type(text).__name__} can't be used inside a text")

    text = str(text)

    if keep_spaces and not text.strip():
        return entities_to_rich_text(text, None)

    parsed = await client.parser.parse(text, parse_mode)
    rich_text = entities_to_rich_text(parsed["message"], parsed["entities"])

    if not keep_spaces:
        return rich_text

    before = text[:len(text) - len(text.lstrip())]
    after = text[len(text.rstrip()):]

    return _concat([entities_to_rich_text(before, None), rich_text, entities_to_rich_text(after, None)])
