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

"""Read the raw blocks of a received rich message as the types that send them."""

from typing import Dict, List, Optional, Union

import pyrogram
from pyrogram import enums, raw, types
from pyrogram.parser.rich_text import rich_text_to_entities

from ..messages_and_media.message import Str

_HEADINGS = {getattr(raw.types, f"PageBlockHeading{size}"): size for size in range(1, 7)}


class ReceivedText(Str):
    """A text of a received rich message: a string with its formatting.

    Like the text of a message it has ``entities``, ``markdown`` and ``html``. ``rich_text`` is the raw
    :obj:`~pyrogram.raw.base.RichText`, with the formatting that message entities can't express. Sending the text again
    in a block sends that, so nothing is lost.
    """

    rich_text: "raw.base.RichText" = None


class BlockReader:
    """Reads raw page blocks. Blocks with no type of their own, or whose file is missing, are kept as they are."""

    def __init__(
        self,
        client: "pyrogram.Client",
        photos: List["raw.base.Photo"],
        documents: List["raw.base.Document"]
    ):
        self.client = client
        self.photos: Dict[int, "raw.types.Photo"] = {p.id: p for p in photos if isinstance(p, raw.types.Photo)}
        self.documents: Dict[int, "raw.types.Document"] = {
            d.id: d for d in documents if isinstance(d, raw.types.Document)
        }

    def read_blocks(self, blocks: List["raw.base.PageBlock"]) -> List[Union["types.RichBlock", "raw.base.PageBlock"]]:
        return types.List(self.read_block(block) or block for block in blocks)

    def read_text(self, rich_text: Optional["raw.base.RichText"]) -> Optional[ReceivedText]:
        """Read a text; None if there isn't one."""
        if rich_text is None or isinstance(rich_text, raw.types.TextEmpty):
            return None

        plain, entities = rich_text_to_entities(rich_text)
        entities = [types.MessageEntity._parse(self.client, entity, {}) for entity in entities]
        text = ReceivedText(plain).init(types.List(filter(None, entities)))
        text.rich_text = rich_text

        return text

    def read_caption(self, caption: "raw.types.PageCaption") -> Dict[str, Optional[ReceivedText]]:
        return dict(caption=self.read_text(caption.text), credit=self.read_text(caption.credit))

    def read_block(self, block: "raw.base.PageBlock") -> Optional["types.RichBlock"]:
        """Read a block; None if it can't be read."""
        t = raw.types

        if type(block) in _HEADINGS:
            return types.RichHeading(self.read_text(block.text) or "", size=_HEADINGS[type(block)])

        if isinstance(block, t.PageBlockParagraph):
            return types.RichParagraph(self.read_text(block.text) or "")

        if isinstance(block, t.PageBlockFooter):
            return types.RichFooter(self.read_text(block.text) or "")

        if isinstance(block, t.PageBlockThinking):
            return types.RichThinking(self.read_text(block.text) or "")

        if isinstance(block, t.PageBlockDivider):
            return types.RichDivider()

        if isinstance(block, t.PageBlockAnchor):
            return types.RichAnchor(block.name)

        if isinstance(block, t.PageBlockMath):
            return types.RichMath(block.source)

        if isinstance(block, t.PageBlockPreformatted):
            return types.RichCode(rich_text_to_entities(block.text)[0], block.language or None)

        if isinstance(block, t.PageBlockPullquote):
            return types.RichPullQuote(self.read_text(block.text) or "", credit=self.read_text(block.caption))

        if isinstance(block, t.PageBlockBlockquote):
            return types.RichQuote(self.read_text(block.text) or "", credit=self.read_text(block.caption),
                                   is_collapsed=block.collapsed)

        if isinstance(block, t.PageBlockBlockquoteBlocks):
            return types.RichQuote(blocks=self.read_blocks(block.blocks), credit=self.read_text(block.caption),
                                   is_collapsed=block.collapsed)

        if isinstance(block, t.PageBlockDetails):
            return types.RichDetails(self.read_text(block.title) or "", self.read_blocks(block.blocks),
                                     is_open=block.open)

        if isinstance(block, t.PageBlockList):
            return types.RichList(types.List(self.read_list_item(item) for item in block.items))

        if isinstance(block, t.PageBlockOrderedList):
            return types.RichList(types.List(self.read_list_item(item) for item in block.items), is_ordered=True,
                                  start=block.start, style=self.read_list_style(block.type),
                                  is_reversed=block.reversed)

        if isinstance(block, t.PageBlockTable):
            return types.RichTable(
                types.List(types.List(self.read_cell(cell) for cell in row.cells) for row in block.rows),
                title=self.read_text(block.title), is_bordered=block.bordered, is_striped=block.striped,
                is_compact=block.compact
            )

        if isinstance(block, t.PageBlockMap) and isinstance(block.geo, t.GeoPoint):
            return types.RichMap(block.geo.lat, block.geo.long, zoom=block.zoom, width=block.w, height=block.h,
                                 **self.read_caption(block.caption))

        if isinstance(block, t.PageBlockCollage):
            return types.RichCollage(self.read_blocks(block.items), **self.read_caption(block.caption))

        if isinstance(block, t.PageBlockSlideshow):
            return types.RichSlideshow(self.read_blocks(block.items), **self.read_caption(block.caption))

        if isinstance(block, t.PageBlockButtonRow):
            return self.read_buttons(block)

        if isinstance(block, (t.PageBlockPhoto, t.PageBlockVideo, t.PageBlockAudio, t.PageBlockDocument)):
            return self.read_file(block)

        return None

    @staticmethod
    def read_list_style(style: Optional[str]) -> Optional["enums.RichListStyle"]:
        return next((s for s in enums.RichListStyle if s.value == style), None)

    def read_list_item(self, item: Union["raw.base.PageListItem", "raw.base.PageListOrderedItem"]):
        content = {}

        if hasattr(item, "blocks"):
            content["blocks"] = self.read_blocks(item.blocks)
        else:
            content["text"] = self.read_text(item.text) or ""

        # Only items of numbered lists have these
        value = getattr(item, "value", None)
        label = getattr(item, "num", None) or ""

        if value is None and label.isascii() and label.isdigit():
            value = int(label)

        return types.RichListItem(
            is_checked=bool(item.checked) if item.checkbox else None,
            value=value,
            style=self.read_list_style(getattr(item, "type", None)),
            **content
        )

    def read_cell(self, cell: "raw.types.PageTableCell") -> "types.RichTableCell":
        horizontal, vertical = enums.RichBlockAlignment, enums.RichVerticalAlignment

        return types.RichTableCell(
            self.read_text(cell.text),
            is_header=cell.header,
            colspan=cell.colspan or 1,
            rowspan=cell.rowspan or 1,
            alignment=(
                horizontal.CENTER if cell.align_center else horizontal.RIGHT if cell.align_right else horizontal.LEFT
            ),
            vertical_alignment=(
                vertical.MIDDLE if cell.valign_middle else vertical.BOTTOM if cell.valign_bottom else vertical.TOP
            )
        )

    def read_buttons(self, block: "raw.types.PageBlockButtonRow") -> Optional["types.RichButtonRow"]:
        buttons = []

        for raw_button in block.buttons:
            button = types.RichButton._parse(raw_button, self.read_text(raw_button.text) or "")

            if button is None:
                return None

            buttons.append(button)

        horizontal = enums.RichBlockAlignment

        return types.RichButtonRow(types.List(buttons), alignment=(
            horizontal.LEFT if block.align_left else horizontal.CENTER if block.align_center
            else horizontal.RIGHT if block.align_right else None
        ))

    def read_file(self, block: "raw.base.PageBlock") -> Optional["types.RichBlock"]:
        caption = self.read_caption(block.caption)

        if isinstance(block, raw.types.PageBlockPhoto):
            photo = types.Photo._parse(self.client, self.photos.get(block.photo_id))
            return types.RichPhoto(photo, has_spoiler=block.spoiler, **caption) if photo else None

        file_id = getattr(block, "video_id", None) or getattr(block, "audio_id", None) \
            or getattr(block, "document_id", None)
        document = self.documents.get(file_id)

        if document is None:
            return None

        attributes = {type(a): a for a in document.attributes}
        file_name = getattr(attributes.get(raw.types.DocumentAttributeFilename), "file_name", None)
        video = attributes.get(raw.types.DocumentAttributeVideo)
        audio = attributes.get(raw.types.DocumentAttributeAudio)

        if isinstance(block, raw.types.PageBlockDocument):
            return types.RichDocument(types.Document._parse(self.client, document, file_name), **caption)

        if isinstance(block, raw.types.PageBlockVideo):
            if raw.types.DocumentAttributeAnimated in attributes:
                animation = types.Animation._parse(self.client, document, video, file_name)
                return types.RichAnimation(animation, has_spoiler=block.spoiler, **caption)

            if video is not None:
                video = types.Video._parse(self.client, document, video, file_name)
                return types.RichVideo(video, has_spoiler=block.spoiler, **caption)

            return None

        if audio is None:
            return None

        if audio.voice:
            return types.RichVoice(types.Voice._parse(self.client, document, audio), **caption)

        return types.RichAudio(types.Audio._parse(self.client, document, audio, file_name), **caption)
