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

"""Offline tests for building rich messages from high-level blocks, and rich ephemeral messages."""

import pytest

from pyrogram import enums, raw, types
from pyrogram.parser.rich_text import entities_to_rich_text, parse_rich_text

from .test_layer_229 import (
    BOT_ID, CHANNEL_ID, CHANNEL_RAW_ID, USER_ID, FakeClient, ephemeral, raw_channel, raw_user, updates, wire
)

T = raw.types


def plain(text):
    return T.TextPlain(text=text)


def concat(*texts):
    return T.TextConcat(texts=list(texts))


@pytest.fixture
def client():
    return FakeClient()


# ---------------------------------------------------------------------------------------------------------------
# Formatted text -> RichText
# ---------------------------------------------------------------------------------------------------------------

def test_entities_to_rich_text_nests_and_counts_utf16():
    # The emoji is two UTF-16 code units: offsets after it must not be off by one
    text = "\U0001f525 bold italic end"
    entities = [
        T.MessageEntityBold(offset=3, length=11),
        T.MessageEntityItalic(offset=8, length=6),
    ]

    assert entities_to_rich_text(text, entities) == concat(
        plain("\U0001f525 "),
        T.TextBold(text=concat(plain("bold "), T.TextItalic(text=plain("italic")))),
        plain(" end"),
    )


def test_entities_to_rich_text_maps_every_kind():
    text = "a b c d e f g h i"
    entities = [
        T.MessageEntityUnderline(offset=0, length=1),
        T.MessageEntityStrike(offset=2, length=1),
        T.MessageEntityCode(offset=4, length=1),
        T.MessageEntitySpoiler(offset=6, length=1),
        T.MessageEntityTextUrl(offset=8, length=1, url="https://example.com"),
        T.MessageEntityCustomEmoji(offset=10, length=1, document_id=77),
        T.MessageEntityMentionName(offset=12, length=1, user_id=5),
        T.MessageEntityBlockquote(offset=14, length=1),
        T.MessageEntityPre(offset=16, length=1, language="py"),
    ]

    result = entities_to_rich_text(text, entities)

    assert result.texts == [
        T.TextUnderline(text=plain("a")), plain(" "),
        T.TextStrike(text=plain("b")), plain(" "),
        T.TextFixed(text=plain("c")), plain(" "),
        T.TextSpoiler(text=plain("d")), plain(" "),
        T.TextUrl(text=plain("e"), url="https://example.com", webpage_id=0), plain(" "),
        T.TextCustomEmoji(document_id=77, alt="f"), plain(" "),
        T.TextUrl(text=plain("g"), url="tg://user?id=5", webpage_id=0), plain(" "),
        plain("h"), plain(" "),  # a quote has no rich text counterpart: kept unformatted
        T.TextFixed(text=plain("i")),
    ]


def test_entities_to_rich_text_edge_cases():
    assert entities_to_rich_text("", None) == T.TextEmpty()
    assert entities_to_rich_text("plain", []) == plain("plain")
    assert entities_to_rich_text("ab", [T.MessageEntityBold(offset=0, length=0)]) == plain("ab")

    # An entity overlapping the end of the one it starts in is cut at that end
    overlapping = entities_to_rich_text("abcdef", [
        T.MessageEntityBold(offset=0, length=4),
        T.MessageEntityItalic(offset=2, length=4),
    ])
    assert overlapping == concat(T.TextBold(text=concat(plain("ab"), T.TextItalic(text=plain("cd")))), plain("ef"))


@pytest.mark.asyncio
async def test_parse_rich_text(client):
    assert await parse_rich_text(client, "Send **Avatar** and `2009`") == concat(
        plain("Send "), T.TextBold(text=plain("Avatar")), plain(" and "), T.TextFixed(text=plain("2009"))
    )
    assert await parse_rich_text(client, "<i>x</i> **y**", enums.ParseMode.HTML) == concat(
        T.TextItalic(text=plain("x")), plain(" **y**")
    )
    assert await parse_rich_text(client, "**y**", enums.ParseMode.DISABLED) == plain("**y**")
    assert await parse_rich_text(client, None) == T.TextEmpty()

    already_rich = T.TextBold(text=plain("as is"))
    assert await parse_rich_text(client, already_rich) is already_rich


# ---------------------------------------------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------------------------------------------

async def write(client, block, parse_mode=None):
    # Every block must survive a serialization round trip, like a request sent to Telegram
    return wire(await block.write(client, parse_mode))


@pytest.mark.asyncio
async def test_text_blocks(client):
    assert await write(client, types.RichParagraph("**hi**")) == T.PageBlockParagraph(text=T.TextBold(text=plain("hi")))
    assert await write(client, types.RichFooter("small")) == T.PageBlockFooter(text=plain("small"))
    assert await write(client, types.RichDivider()) == T.PageBlockDivider()
    assert await write(client, types.RichMath("e=mc^2")) == T.PageBlockMath(source="e=mc^2")

    # Preformatted text is never parsed for formatting
    assert await write(client, types.RichCode("**x**", "python")) == T.PageBlockPreformatted(
        text=plain("**x**"), language="python"
    )


@pytest.mark.asyncio
async def test_headings(client):
    assert await write(client, types.RichHeading("Title")) == T.PageBlockHeading1(text=plain("Title"))
    assert await write(client, types.RichHeading("Small", size=6)) == T.PageBlockHeading6(text=plain("Small"))

    for size in (0, 7):
        with pytest.raises(ValueError):
            types.RichHeading("x", size=size)


@pytest.mark.asyncio
async def test_quotes(client):
    quote = await write(client, types.RichQuote("Send `Avatar`"))
    assert quote == wire(T.PageBlockBlockquote(text=concat(plain("Send "), T.TextFixed(text=plain("Avatar"))),
                                               caption=T.TextEmpty()))
    assert not quote.collapsed

    blocks_quote = await write(client, types.RichQuote(blocks=[types.RichParagraph("a")], credit="me",
                                                       is_collapsed=True))
    assert isinstance(blocks_quote, T.PageBlockBlockquoteBlocks)
    assert blocks_quote.blocks == [T.PageBlockParagraph(text=plain("a"))]
    assert blocks_quote.caption == plain("me") and blocks_quote.collapsed is True

    with pytest.raises(ValueError):
        types.RichQuote()

    with pytest.raises(ValueError):
        types.RichQuote("a", blocks=[types.RichParagraph("b")])


@pytest.mark.asyncio
async def test_details(client):
    closed = await write(client, types.RichDetails("How to search", [types.RichParagraph("Type a name")]))
    assert closed.title == plain("How to search") and not closed.open
    assert closed.blocks == [T.PageBlockParagraph(text=plain("Type a name"))]

    opened = await write(client, types.RichDetails("Open", [types.RichDivider()], is_open=True))
    assert opened.open is True


@pytest.mark.asyncio
async def test_lists(client):
    bullets = await write(client, types.RichList(["one", "**two**", [types.RichParagraph("three")]]))
    assert bullets == wire(T.PageBlockList(items=[
        T.PageListItemText(text=plain("one")),
        T.PageListItemText(text=T.TextBold(text=plain("two"))),
        T.PageListItemBlocks(blocks=[T.PageBlockParagraph(text=plain("three"))]),
    ]))

    numbered = await write(client, types.RichList(["a", [types.RichDivider()]], is_ordered=True, start=3))
    assert isinstance(numbered, T.PageBlockOrderedList) and numbered.start == 3
    assert numbered.items == [wire(T.PageListOrderedItemText(text=plain("a"))),
                              wire(T.PageListOrderedItemBlocks(blocks=[T.PageBlockDivider()]))]


@pytest.mark.asyncio
async def test_buttons(client):
    row = await write(client, types.RichButtonRow([
        types.RichButton("Site", url="https://example.com", style=enums.ButtonStyle.PRIMARY),
        types.RichButton("Data", callback_data="press", style=enums.ButtonStyle.DANGER),
        types.RichButton("App", web_app_url="https://app.example.com", style=enums.ButtonStyle.SUCCESS),
        types.RichButton("Copy", copy_text="code", style=enums.ButtonStyle.LINK),
        types.RichButton("Profile", user_id=USER_ID),
        types.RichButton("Bytes", callback_data=b"\x00\x01"),
    ]))

    site, data, app, copy, profile, raw_bytes = row.buttons
    assert site == wire(T.PageButton(text=plain("Site"), type=T.InlineButtonTypeUrl(url="https://example.com"),
                                     style=T.RichButtonStyle(bg_primary=True)))
    assert data.type == wire(T.InlineButtonTypeCallback(data=b"press")) and data.style.bg_danger
    assert app.type == T.InlineButtonTypeWebView(url="https://app.example.com") and app.style.bg_success
    assert copy.type == T.InlineButtonTypeCopy(copy_text="code") and copy.style.link
    assert profile.type == T.InlineButtonTypeUserProfile(user_id=USER_ID) and profile.style is None
    assert raw_bytes.type.data == b"\x00\x01"

    # Without an alignment the buttons stretch over the whole width
    assert not (row.align_left or row.align_center or row.align_right)

    centered = await write(client, types.RichButtonRow([types.RichButton("x", url="https://e.com")],
                                                       alignment=enums.RichBlockAlignment.CENTER))
    assert centered.align_center is True and not centered.align_left

    for kwargs in ({}, {"url": "https://e.com", "copy_text": "x"}):
        with pytest.raises(ValueError):
            types.RichButton("x", **kwargs)


# ---------------------------------------------------------------------------------------------------------------
# InputRichMessage and the methods
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_input_rich_message(client):
    raw_block = T.PageBlockKicker(text=plain("raw blocks pass through"))
    message = wire(await types.InputRichMessage(
        blocks=[types.RichParagraph("<b>x</b> **y**"), raw_block],
        parse_mode=enums.ParseMode.HTML, is_rtl=True, disable_auto_links=True
    ).write(client))

    assert isinstance(message, T.InputRichMessage) and message.rtl and message.noautolink
    assert message.blocks == [T.PageBlockParagraph(text=concat(T.TextBold(text=plain("x")), plain(" **y**"))),
                              raw_block]

    html = await types.InputRichMessage(html="<h1>x</h1>").write(client)
    assert html == T.InputRichMessageHTML(html="<h1>x</h1>")
    markdown = await types.InputRichMessage(markdown="# x").write(client)
    assert markdown == T.InputRichMessageMarkdown(markdown="# x")

    for kwargs in ({}, {"html": "a", "markdown": "b"}):
        with pytest.raises(ValueError):
            types.InputRichMessage(**kwargs)

    with pytest.raises(TypeError):
        await types.InputRichMessage(blocks=["not a block"]).write(client)


def sent_channel_message():
    return updates(
        T.UpdateNewChannelMessage(message=T.Message(id=9, peer_id=T.PeerChannel(channel_id=CHANNEL_RAW_ID), date=1,
                                                    message=""), pts=1, pts_count=1),
        chats=[raw_channel()]
    )


@pytest.mark.asyncio
async def test_send_and_edit_rich_message_with_blocks(client):
    client.responses = [sent_channel_message()]

    await client.send_rich_message(CHANNEL_ID, blocks=[types.RichHeading("Notes"), types.RichParagraph("**new**")])

    sent = client.requests[0].rich_message
    assert sent == T.InputRichMessage(blocks=[T.PageBlockHeading1(text=plain("Notes")),
                                             T.PageBlockParagraph(text=T.TextBold(text=plain("new")))])

    client.responses = [updates(T.UpdateEditChannelMessage(
        message=T.Message(id=9, peer_id=T.PeerChannel(channel_id=CHANNEL_RAW_ID), date=1, message=""),
        pts=2, pts_count=1), chats=[raw_channel()])]

    await client.edit_rich_message(CHANNEL_ID, 9, rich_message=types.InputRichMessage(blocks=[types.RichDivider()]))
    assert client.requests[1].rich_message == T.InputRichMessage(blocks=[T.PageBlockDivider()])

    with pytest.raises(ValueError):
        await client.send_rich_message(CHANNEL_ID, html="<b>x</b>", blocks=[types.RichDivider()])


@pytest.mark.asyncio
async def test_input_rich_message_content_with_blocks(client):
    content = types.InputRichMessageContent(blocks=[types.RichParagraph("inline")])
    written = wire(await content.write(client, None))

    assert written.rich_message == wire(T.InputRichMessage(blocks=[T.PageBlockParagraph(text=plain("inline"))]))


def sent_ephemeral():
    return updates(T.UpdateNewEphemeralMessage(message=ephemeral()), users=[raw_user(), raw_user(BOT_ID, bot=True)],
                   chats=[raw_channel()])


@pytest.mark.asyncio
async def test_send_ephemeral_message_with_rich_message(client):
    client.responses = [sent_ephemeral()]

    rich = types.InputRichMessage(blocks=[types.RichHeading("Welcome!")])
    await client.send_ephemeral_message(CHANNEL_ID, USER_ID, "<b>Welcome</b>", parse_mode=enums.ParseMode.HTML,
                                        rich_message=rich)

    request = client.requests[0]
    assert isinstance(request, raw.functions.ephemeral.SendMessage)
    assert request.receiver_id == T.InputUser(user_id=USER_ID, access_hash=7)
    # The plain text stays alongside, for apps that can't show rich messages
    assert request.message == "Welcome" and request.entities == [T.MessageEntityBold(offset=0, length=7)]
    assert request.rich_message == T.InputRichMessage(blocks=[T.PageBlockHeading1(text=plain("Welcome!"))])

    # A rich message alone works too
    client.responses = [sent_ephemeral()]
    await client.send_ephemeral_message(CHANNEL_ID, USER_ID, rich_message=rich)
    assert client.requests[1].message == "" and client.requests[1].rich_message is not None

    with pytest.raises(ValueError):
        await client.send_ephemeral_message(CHANNEL_ID, USER_ID)


@pytest.mark.asyncio
async def test_rich_ephemeral_without_rich_message_is_unchanged(client):
    client.responses = [sent_ephemeral()]

    await client.send_ephemeral_message(CHANNEL_ID, USER_ID, "secret")

    assert client.requests[0].rich_message is None and client.requests[0].message == "secret"


@pytest.mark.asyncio
async def test_edit_ephemeral_message_with_rich_message(client):
    client.responses = [updates()]

    await client.edit_ephemeral_message(CHANNEL_ID, USER_ID, 5,
                                        rich_message=types.InputRichMessage(markdown="# Edited"))

    request = client.requests[0]
    assert isinstance(request, raw.functions.ephemeral.EditMessage)
    assert request.rich_message == T.InputRichMessageMarkdown(markdown="# Edited") and request.message is None


@pytest.mark.asyncio
async def test_blocks_build_the_same_welcome_as_raw_code(client):
    """The welcome that Hawk Filter Bot builds from raw blocks, rebuilt with the high-level types."""
    def rich(text):
        return concat(plain("Send "), T.TextBold(text=plain(text)), plain(" to search"))

    by_hand = T.InputRichMessage(blocks=[
        T.PageBlockHeading1(text=plain("Welcome, Ana!")),
        T.PageBlockParagraph(text=rich("a title")),
        T.PageBlockDetails(title=plain("Searching"), blocks=[
            T.PageBlockParagraph(text=rich("a movie")),
            T.PageBlockBlockquote(text=concat(plain("Example: "), T.TextFixed(text=plain("Avatar 2009"))),
                                  caption=T.TextEmpty()),
        ], open=True),
        T.PageBlockButtonRow(buttons=[
            T.PageButton(text=plain("Updates"), type=T.InlineButtonTypeUrl(url="https://t.me/updates"),
                         style=T.RichButtonStyle(bg_primary=True)),
            T.PageButton(text=plain("YouTube"), type=T.InlineButtonTypeUrl(url="https://youtube.com/@x"),
                         style=T.RichButtonStyle(bg_danger=True)),
        ]),
        T.PageBlockFooter(text=T.TextItalic(text=plain("Enjoy!"))),
    ])

    high_level = await types.InputRichMessage(blocks=[
        types.RichHeading("Welcome, Ana!"),
        types.RichParagraph("Send **a title** to search"),
        types.RichDetails("Searching", [
            types.RichParagraph("Send **a movie** to search"),
            types.RichQuote("Example: `Avatar 2009`"),
        ], is_open=True),
        types.RichButtonRow([
            types.RichButton("Updates", url="https://t.me/updates", style=enums.ButtonStyle.PRIMARY),
            types.RichButton("YouTube", url="https://youtube.com/@x", style=enums.ButtonStyle.DANGER),
        ]),
        types.RichFooter("__Enjoy!__"),
    ]).write(client)

    assert wire(high_level) == wire(by_hand)
