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

import html
import logging
import re
from html.parser import HTMLParser
from typing import Optional

import pyrogram
from pyrogram import raw
from pyrogram.enums import MessageEntityType
from pyrogram.errors import PeerIdInvalid
from . import utils

log = logging.getLogger(__name__)

# Opening tags with simple attributes, at the beginning of a text (with the whitespace around them)
OPENING_TAG_RE = re.compile(r"<[\w=\s\"]*>")
LEADING_TAGS_RE = re.compile(r"\s*((?:<[\w=\s\"]*>\s*)+)")
CLOSING_TAG_AT_END_RE = re.compile(r"</\w*>\Z")
# Only this many characters at the end are searched for a closing tag, so the search can't scan the whole text
MAX_TAG_LENGTH = 64


class Parser(HTMLParser):
    MENTION_RE = re.compile(r"tg://user\?id=(\d+)")

    def __init__(self, client: "pyrogram.Client"):
        super().__init__()

        self.client = client

        self.text = ""
        self.entities = []
        self.tag_entities = {}

    @staticmethod
    def parse_id(value: Optional[str]) -> Optional[int]:
        """The id in a tag, None if it isn't one. Ids are 64-bit numbers"""
        try:
            number = int(value)
        except (TypeError, ValueError):
            return None

        return number if -2 ** 63 <= number < 2 ** 63 else None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        extra = {}

        if tag in ["b", "strong"]:
            entity = raw.types.MessageEntityBold
        elif tag in ["i", "em"]:
            entity = raw.types.MessageEntityItalic
        elif tag == "u":
            entity = raw.types.MessageEntityUnderline
        elif tag in ["s", "del", "strike"]:
            entity = raw.types.MessageEntityStrike
        elif tag == "blockquote":
            entity = raw.types.MessageEntityBlockquote
            extra["collapsed"] = bool("expandable" in attrs.keys())
        elif tag == "code":
            entity = raw.types.MessageEntityCode
        elif tag == "pre":
            entity = raw.types.MessageEntityPre
            extra["language"] = attrs.get("language", "")
        elif tag == "spoiler":
            entity = raw.types.MessageEntitySpoiler
        elif tag == "a":
            url = attrs.get("href", "")

            mention = Parser.MENTION_RE.match(url)

            if mention:
                entity = raw.types.InputMessageEntityMentionName
                extra["user_id"] = self.parse_id(mention.group(1))

                if extra["user_id"] is None:
                    return
            else:
                entity = raw.types.MessageEntityTextUrl
                extra["url"] = url
        elif tag == "emoji":
            entity = raw.types.MessageEntityCustomEmoji
            extra["document_id"] = self.parse_id(attrs.get("id"))

            # Like a tag that doesn't exist: the text in it, usually a normal emoji, is kept
            if extra["document_id"] is None:
                return
        else:
            return

        if tag not in self.tag_entities:
            self.tag_entities[tag] = []

        self.tag_entities[tag].append(entity(offset=len(self.text), length=0, **extra))

    def handle_data(self, data):
        data = html.unescape(data)

        for entities in self.tag_entities.values():
            for entity in entities:
                entity.length += len(data)

        self.text += data

    def handle_endtag(self, tag):
        try:
            self.entities.append(self.tag_entities[tag].pop())
        except (KeyError, IndexError):
            line, offset = self.getpos()
            offset += 1

            log.debug("Unmatched closing tag </%s> at line %s:%s", tag, line, offset)
        else:
            if not self.tag_entities[tag]:
                self.tag_entities.pop(tag)

    def error(self, message):
        pass


class HTML:
    def __init__(self, client: Optional["pyrogram.Client"]):
        self.client = client

    @staticmethod
    def strip_around_edge_tags(text: str) -> str:
        """Strip the whitespace at the beginning and the end of the text, also around the tags there, keeping the tags.

        Each tag is matched whole: "<" and ">" used to be allowed inside one, so "<b>5 > 3</b>" lost the space after
        ">" (as if "<b>5 >" were the tag) and "<i><b>x </b>c</i>" the one before "</b>". Both steps are linear.
        """
        leading = LEADING_TAGS_RE.match(text)

        if leading:
            text = "".join(OPENING_TAG_RE.findall(leading.group(1))) + text[leading.end():]

        rest = text.rstrip()
        closing_tags = []

        while rest.endswith(">"):
            closing = CLOSING_TAG_AT_END_RE.search(rest, max(0, len(rest) - MAX_TAG_LENGTH))

            if not closing:
                break

            closing_tags.append(closing.group(0))
            rest = rest[:closing.start()].rstrip()

        if closing_tags:
            text = rest + "".join(reversed(closing_tags))

        return text

    async def parse(self, text: str):
        text = self.strip_around_edge_tags(text)

        parser = Parser(self.client)
        parser.feed(utils.add_surrogates(text))
        parser.close()

        if parser.tag_entities:
            unclosed_tags = []

            for tag, entities in parser.tag_entities.items():
                unclosed_tags.append(f"<{tag}> (x{len(entities)})")

            log.info("Unclosed tags: %s", ", ".join(unclosed_tags))

        entities = []

        for entity in parser.entities:
            if isinstance(entity, raw.types.InputMessageEntityMentionName):
                try:
                    if self.client is not None:
                        entity.user_id = await self.client.resolve_peer(entity.user_id)
                except PeerIdInvalid:
                    continue

            entities.append(entity)

        # Remove zero-length entities
        entities = list(filter(lambda x: x.length > 0, entities))

        return {
            "message": utils.remove_surrogates(parser.text),
            "entities": sorted(entities, key=lambda e: e.offset) or None
        }

    @staticmethod
    def unparse(text: str, entities: list):
        def parse_one(entity):
            """
            Parses a single entity and returns (start_tag, start), (end_tag, end)
            """
            entity_type = entity.type
            start = entity.offset
            end = start + entity.length

            if entity_type in (
                MessageEntityType.BOLD,
                MessageEntityType.ITALIC,
                MessageEntityType.UNDERLINE,
                MessageEntityType.STRIKETHROUGH,
            ):
                name = entity_type.name[0].lower()
                start_tag = f"<{name}>"
                end_tag = f"</{name}>"
            elif entity_type == MessageEntityType.PRE:
                name = entity_type.name.lower()
                language = getattr(entity, "language", "") or ""
                # The language is free text chosen by the sender: it must not be able to close the attribute
                start_tag = f'<{name} language="{html.escape(language)}">' if language else f"<{name}>"
                end_tag = f"</{name}>"
            elif entity_type == MessageEntityType.EXPANDABLE_BLOCKQUOTE:
                name = "blockquote"
                start_tag = f"<{name} expandable>"
                end_tag = f"</{name}>"
            elif entity_type in (
                MessageEntityType.CODE,
                MessageEntityType.BLOCKQUOTE,
                MessageEntityType.SPOILER,
            ):
                name = entity_type.name.lower()
                start_tag = f"<{name}>"
                end_tag = f"</{name}>"
            elif entity_type == MessageEntityType.TEXT_LINK:
                url = entity.url
                start_tag = f'<a href="{html.escape(url)}">'
                end_tag = "</a>"
            elif entity_type == MessageEntityType.TEXT_MENTION:
                user = entity.user
                start_tag = f'<a href="tg://user?id={user.id}">'
                end_tag = "</a>"
            elif entity_type == MessageEntityType.CUSTOM_EMOJI:
                custom_emoji_id = entity.custom_emoji_id
                start_tag = f'<emoji id="{custom_emoji_id}">'
                end_tag = "</emoji>"
            else:
                return

            return (start_tag, start), (end_tag, end)

        def recursive(entity_i: int) -> int:
            """
            Takes the index of the entity to start parsing from, returns the number of parsed entities inside it.
            Uses entities_offsets as a stack, pushing (start_tag, start) first, then parsing nested entities,
            and finally pushing (end_tag, end) to the stack.
            No need to sort at the end.
            """
            this = parse_one(entities[entity_i])
            if this is None:
                return 1
            (start_tag, start), (end_tag, end) = this
            entities_offsets.append((start_tag, start))
            internal_i = entity_i + 1
            # while the next entity is inside the current one, keep parsing
            while internal_i < len(entities) and entities[internal_i].offset < end:
                internal_i += recursive(internal_i)
            entities_offsets.append((end_tag, end))
            return internal_i - entity_i

        text = utils.add_surrogates(text)

        entities_offsets = []

        entities = utils.keep_characters_whole(text, entities)

        # main loop for first-level entities
        i = 0
        while i < len(entities):
            i += recursive(i)

        # Every piece of text is escaped, including the parts before, between and after the entities: the text comes
        # from other users, and markup in it must stay literal when the result is sent again with HTML parsing
        parts = []
        last_offset = len(text)

        for tag, offset in reversed(entities_offsets):
            parts.append(html.escape(text[offset:last_offset], quote=False))
            parts.append(tag)
            last_offset = offset

        parts.append(html.escape(text[:last_offset], quote=False))

        return utils.remove_surrogates("".join(reversed(parts)))
