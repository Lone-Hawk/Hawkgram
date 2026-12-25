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

"""Offline tests for reading the blocks of received rich messages, and inline buttons that limit the kinds of chat."""

from datetime import datetime

import pytest

from pyrogram import enums, raw, types
from pyrogram.errors import PeerIdInvalid
from pyrogram.file_id import FileType
from pyrogram.parser.rich_text import parse_rich_text, rich_text_to_entities

from .test_layer_229 import CHANNEL_ID, USER_ID, FakeClient, wire
from .test_rich_blocks import concat, file_id, input_photo, photo_file_id, plain, sent_channel_message, sent_ephemeral

T = raw.types
E = enums.MessageEntityType


@pytest.fixture
def client():
    return FakeClient()


def raw_photo(media_id):
    return T.Photo(id=media_id, access_hash=11, file_reference=b"ref", date=1, dc_id=2,
                   sizes=[T.PhotoSize(type="x", w=10, h=10, size=100)])


def raw_document(media_id, *attributes):
    return T.Document(id=media_id, access_hash=11, file_reference=b"ref", date=1, mime_type="a/b", size=4, dc_id=2,
                      attributes=[*attributes, T.DocumentAttributeFilename(file_name="file")])


VIDEO = T.DocumentAttributeVideo(duration=1, w=2, h=3)
PHOTOS = [raw_photo(1)]
DOCUMENTS = [
    raw_document(2, VIDEO),
    raw_document(3, VIDEO, T.DocumentAttributeAnimated()),
    raw_document(4, T.DocumentAttributeAudio(duration=5, title="Song")),
    raw_document(5, T.DocumentAttributeAudio(duration=5, voice=True)),
    raw_document(6),
]


def same(first, second):
    """Compare raw objects (or lists of them) by what is sent: == doesn't look at their types."""
    if isinstance(first, list):
        return len(first) == len(second) and all(map(same, first, second))

    return first.write() == second.write()


def received(*blocks, photos=PHOTOS, documents=DOCUMENTS):
    return types.RichMessage._parse(None, wire(T.RichMessage(blocks=list(blocks), photos=photos,
                                                             documents=documents)))


def as_received(value):
    """Replace the objects that only exist in sent messages with the ones Telegram answers with."""
    if isinstance(value, list):
        return [as_received(v) for v in value]

    if isinstance(value, T.InputPageBlockMap):
        return T.PageBlockMap(geo=T.GeoPoint(lat=value.geo.lat, long=value.geo.long, access_hash=0), zoom=value.zoom,
                              w=value.w, h=value.h, caption=value.caption)

    if isinstance(value, T.InputInlineButtonTypeUserProfile):
        return T.InlineButtonTypeUserProfile(user_id=value.user_id.user_id)

    if isinstance(value, raw.core.TLObject):
        for name in value.__slots__:
            setattr(value, name, as_received(getattr(value, name)))

    return value


BLOCKS = [
    types.RichHeading("**Big** one", size=3),
    types.RichParagraph(["H", types.RichText("2", enums.RichTextStyle.SUBSCRIPT), "O ", types.RichMath("x^2"),
                         types.RichDate(" now", datetime.fromtimestamp(1647531900), "wDT")]),
    types.RichParagraph(types.RichText("note", anchor="n")),
    types.RichFooter("small"),
    types.RichDivider(),
    types.RichAnchor("top"),
    types.RichMath("e=mc^2"),
    types.RichCode("print(1)", "python"),
    types.RichThinking("Hm"),
    types.RichPullQuote("**pull**", credit="me"),
    types.RichQuote("text", credit="me", is_collapsed=True),
    types.RichQuote(blocks=[types.RichParagraph("a")]),
    types.RichDetails("More", [types.RichPhoto(photo_file_id(1))], is_open=True),
    types.RichList(["one", types.RichListItem("two", is_checked=True), types.RichListItem("three", is_checked=False),
                    [types.RichDivider()]]),
    types.RichList(["one", types.RichListItem("two", value=7, style=enums.RichListStyle.LOWER_ALPHA)],
                   is_ordered=True, start=3, style=enums.RichListStyle.UPPER_ROMAN, is_reversed=True),
    types.RichTable([["A", types.RichTableCell("B", colspan=2, rowspan=3,
                                               alignment=enums.RichBlockAlignment.RIGHT,
                                               vertical_alignment=enums.RichVerticalAlignment.MIDDLE)], [None]],
                    title="T", has_header=True, is_bordered=True, is_striped=True, is_compact=True),
    types.RichMap(41.5, 12.25, zoom=14, width=600, height=300, caption="Rome"),
    types.RichCollage([types.RichPhoto(photo_file_id(1), has_spoiler=True)], caption="c", credit="d"),
    types.RichSlideshow([types.RichVideo(file_id(FileType.VIDEO, 2), caption="**v**", has_spoiler=True)]),
    types.RichAnimation(file_id(FileType.ANIMATION, 3)),
    types.RichAudio(file_id(FileType.AUDIO, 4), caption="a"),
    types.RichVoice(file_id(FileType.VOICE, 5)),
    types.RichDocument(file_id(FileType.DOCUMENT, 6), credit="x"),
    types.RichButtonRow([
        types.RichButton("**Site**", url="https://e.com", style=enums.ButtonStyle.PRIMARY),
        types.RichButton("Data", callback_data="d", style=enums.ButtonStyle.LINK),
        types.RichButton("Bytes", callback_data=b"\xff"),
        types.RichButton("App", web_app_url="https://a.com"),
        types.RichButton("Copy", copy_text="c"),
        types.RichButton("User", user_id=USER_ID),
        types.RichButton("Inline", switch_inline_query="q"),
        types.RichButton("Here", switch_inline_query_current_chat="q"),
        types.RichButton("Choose", switch_inline_query_chosen_chat=types.SwitchInlineQueryChosenChat(
            "q", allow_group_chats=True)),
        types.RichButton("Off", is_disabled=True),
    ], alignment=enums.RichBlockAlignment.CENTER),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("block", BLOCKS, ids=lambda b: type(b).__name__)
async def test_received_block_is_the_type_that_sends_it(client, block):
    sent = wire(await types.InputRichMessage(blocks=[block]).write(client))
    message = received(*as_received(wire(sent).blocks))

    parsed, = message.rich_blocks
    assert type(parsed) is type(block)

    # Sending it again gives the same message, files included
    again = wire(await types.InputRichMessage(blocks=[parsed]).write(client))
    assert same(again, sent) and client.requests == []


def test_texts_are_strings_that_know_their_formatting():
    text = concat(plain("\U0001f525 Read "), T.TextUrl(text=T.TextBold(text=plain("this")), url="https://e.com",
                                                      webpage_id=0))
    paragraph, = received(T.PageBlockParagraph(text=text)).rich_blocks

    assert isinstance(paragraph.text, str) and paragraph.text == "\U0001f525 Read this"
    assert [(e.type, e.offset, e.length, e.url) for e in paragraph.text.entities] == [
        (E.TEXT_LINK, 8, 4, "https://e.com"), (E.BOLD, 8, 4, None)
    ]
    assert paragraph.text.html == '\U0001f525 Read <a href="https://e.com"><b>this</b></a>'
    assert paragraph.text.rich_text == text


def test_rich_text_to_entities():
    kinds = [
        (T.TextItalic, T.MessageEntityItalic), (T.TextUnderline, T.MessageEntityUnderline),
        (T.TextStrike, T.MessageEntityStrike), (T.TextFixed, T.MessageEntityCode),
        (T.TextSpoiler, T.MessageEntitySpoiler), (T.TextMention, T.MessageEntityMention),
        (T.TextHashtag, T.MessageEntityHashtag), (T.TextCashtag, T.MessageEntityCashtag),
        (T.TextBotCommand, T.MessageEntityBotCommand), (T.TextAutoUrl, T.MessageEntityUrl),
        (T.TextAutoEmail, T.MessageEntityEmail), (T.TextAutoPhone, T.MessageEntityPhone),
        (T.TextBankCard, T.MessageEntityBankCard), (T.TextTonAddress, T.MessageEntityTonAddress),
    ]
    for rich, entity in kinds:
        assert rich_text_to_entities(rich(text=plain("ab"))) == ("ab", [entity(offset=0, length=2)])

    link = T.MessageEntityTextUrl
    for rich, entity in (
        (T.TextEmail(text=plain("ab"), email="a@b.c"), link(offset=0, length=2, url="mailto:a@b.c")),
        (T.TextPhone(text=plain("ab"), phone="+1"), link(offset=0, length=2, url="tel:+1")),
        (T.TextMentionName(text=plain("ab"), user_id=5), link(offset=0, length=2, url="tg://user?id=5")),
        (T.TextCustomEmoji(document_id=7, alt="ab"), T.MessageEntityCustomEmoji(offset=0, length=2, document_id=7)),
        (T.TextDate(text=plain("ab"), date=9, relative=True),
         T.MessageEntityFormattedDate(offset=0, length=2, date=9, relative=True)),
    ):
        assert wire(rich_text_to_entities(rich)[1][0]) == wire(entity)

    # No message entity exists for these: only their text is left
    for rich in (T.TextMarked(text=plain("ab")), T.TextSubscript(text=plain("ab")), T.TextMath(source="ab"),
                 T.TextAnchor(text=plain("ab"), name="n")):
        assert rich_text_to_entities(rich) == ("ab", [])

    assert rich_text_to_entities(T.TextEmpty()) == ("", []) == rich_text_to_entities(T.TextBold(text=T.TextEmpty()))
    assert rich_text_to_entities(T.TextImage(document_id=1, w=1, h=1)) == ("", [])


def test_files_are_the_usual_media_types():
    caption = T.PageCaption(text=T.TextEmpty(), credit=T.TextEmpty())
    photo, video, gif, audio, voice, document = received(
        T.PageBlockPhoto(photo_id=1, caption=caption), T.PageBlockVideo(video_id=2, caption=caption),
        T.PageBlockVideo(video_id=3, caption=caption), T.PageBlockAudio(audio_id=4, caption=caption),
        T.PageBlockAudio(audio_id=5, caption=caption), T.PageBlockDocument(document_id=6, caption=caption),
    ).rich_blocks

    assert isinstance(photo.photo, types.Photo) and photo.caption is None and photo.credit is None
    assert isinstance(video.video, types.Video) and video.video.width == 2
    assert isinstance(gif.animation, types.Animation) and isinstance(audio.audio, types.Audio)
    assert isinstance(voice.voice, types.Voice) and isinstance(document.document, types.Document)


@pytest.mark.asyncio
async def test_media_objects_can_be_sent_in_blocks(client):
    block, = received(T.PageBlockPhoto(photo_id=1, caption=T.PageCaption(text=T.TextEmpty(),
                                                                         credit=T.TextEmpty()))).rich_blocks
    message = await types.InputRichMessage(blocks=[types.RichPhoto(block.photo, caption="new")]).write(client)

    assert message.photos == [input_photo(1)]

    # A media object of the wrong kind is refused like a file_id of the wrong kind
    with pytest.raises(ValueError):
        await types.InputRichMessage(blocks=[types.RichVideo(block.photo)]).write(client)


def test_blocks_without_a_type_stay_raw():
    caption = T.PageCaption(text=T.TextEmpty(), credit=T.TextEmpty())
    unknown = [
        T.PageBlockUnsupported(), T.PageBlockKicker(text=plain("x")),
        T.PageBlockPhoto(photo_id=99, caption=caption), T.PageBlockVideo(video_id=99, caption=caption),
        T.PageBlockVideo(video_id=6, caption=caption), T.PageBlockAudio(audio_id=6, caption=caption),
        T.PageBlockMap(geo=T.GeoPointEmpty(), zoom=1, w=1, h=1, caption=caption),
        T.PageBlockButtonRow(buttons=[T.PageButton(text=plain("Pay"), type=T.InlineButtonTypeBuy())]),
    ]
    message = received(*unknown)

    assert same(message.rich_blocks, [wire(b) for b in unknown])

    nested, = received(T.PageBlockDetails(title=plain("t"), blocks=[T.PageBlockUnsupported()])).rich_blocks
    assert same(nested.blocks, [T.PageBlockUnsupported()])


def test_raw_blocks_are_unchanged():
    # Hawk Filter Bot's moderation walks the raw blocks
    message = received(T.PageBlockParagraph(text=plain("x")))

    assert message.rich_blocks and message.blocks == [T.PageBlockParagraph(text=plain("x"))]
    assert received().rich_blocks == []


def test_numbers_written_as_labels_are_read():
    ordered, = received(T.PageBlockOrderedList(items=[
        T.PageListOrderedItemText(text=plain("a"), num="4"), T.PageListOrderedItemText(text=plain("b"), num="x."),
        T.PageListOrderedItemText(text=plain("c"), value=2, num="9", type="?"),
    ])).rich_blocks

    assert [item.value for item in ordered.items] == [4, None, 2]
    assert ordered.items[2].style is None


# ---------------------------------------------------------------------------------------------------------------
# Sending received rich messages again: Telegram answers with types that only it may create
# ---------------------------------------------------------------------------------------------------------------

EMPTY_CAPTION = T.PageCaption(text=T.TextEmpty(), credit=T.TextEmpty())
DETECTED = ("TextMention", "TextHashtag", "TextBotCommand", "TextCashtag", "TextAutoUrl", "TextAutoEmail",
            "TextAutoPhone", "TextBankCard", "TextTonAddress")


async def send_again(client, *blocks, way):
    """Send a received message again, whole or by its blocks, and return the blocks and users that are sent."""
    message = received(*blocks)
    before = [block.write() for block in message.blocks]
    kwargs = {"rich_message": message} if way == "rich_message" else {"blocks": message.rich_blocks}
    sent = wire(await types.RichMessage._build_input(client, **kwargs))

    assert [block.write() for block in message.blocks] == before, "the received message was changed"
    return sent.blocks, sent.users


both_ways = pytest.mark.parametrize("way", ["rich_message", "rich_blocks"])


@both_ways
@pytest.mark.asyncio
async def test_detected_texts_are_sent_as_plain_text(client, way):
    texts = [getattr(T, name)(text=T.TextBold(text=plain(name))) for name in DETECTED]
    blocks, _ = await send_again(client, T.PageBlockParagraph(text=concat(*texts)), T.PageBlockDetails(
        title=texts[0], blocks=[T.PageBlockList(items=[T.PageListItemText(text=texts[1])])]), way=way)

    assert same(blocks[0].text, concat(*[T.TextBold(text=plain(name)) for name in DETECTED]))
    assert same(blocks[1].title, T.TextBold(text=plain("TextMention")))
    assert same(blocks[1].blocks[0].items[0].text, T.TextBold(text=plain("TextHashtag")))


@both_ways
@pytest.mark.asyncio
async def test_maps_and_buttons_are_sent_in_their_input_form(client, way):
    blocks, _ = await send_again(
        client,
        T.PageBlockMap(geo=T.GeoPoint(lat=1.5, long=2.5, access_hash=3), zoom=5, w=6, h=7, caption=EMPTY_CAPTION),
        T.PageBlockButtonRow(buttons=[T.PageButton(text=plain("Me"),
                                                   type=T.InlineButtonTypeUserProfile(user_id=USER_ID))]),
        T.PageBlockParagraph(text=T.TextButton(text=plain("Me"),
                                               type=T.InlineButtonTypeUserProfile(user_id=USER_ID))),
        way=way
    )
    profile = T.InputInlineButtonTypeUserProfile(user_id=T.InputUser(user_id=USER_ID, access_hash=7))

    assert same(blocks[0], T.InputPageBlockMap(geo=T.InputGeoPoint(lat=1.5, long=2.5), zoom=5, w=6, h=7,
                                               caption=EMPTY_CAPTION))
    assert same(blocks[1].buttons[0].type, profile) and same(blocks[2].text.type, profile)


@both_ways
@pytest.mark.asyncio
async def test_login_buttons_are_sent_in_their_input_form(client, way):
    blocks, _ = await send_again(client, T.PageBlockButtonRow(buttons=[T.PageButton(
        text=plain("Log in"), type=T.InlineButtonTypeUrlAuth(url="https://e.com", button_id=4, fwd_text="Open"))]),
        way=way)

    assert same(blocks[0].buttons[0].type, T.InputInlineButtonTypeUrlAuth(url="https://e.com", fwd_text="Open",
                                                                          bot=T.InputUserSelf()))


@both_ways
@pytest.mark.asyncio
async def test_mentioned_users_are_sent_along(client, way):
    mention = T.TextMentionName(text=plain("Ana"), user_id=USER_ID)
    blocks, users = await send_again(client, T.PageBlockParagraph(text=concat(mention, plain(" "), mention)), way=way)

    assert same(blocks[0].text, concat(mention, plain(" "), mention))
    assert same(users, [T.InputUser(user_id=USER_ID, access_hash=7)])


@both_ways
@pytest.mark.asyncio
async def test_unknown_users_become_links(client, monkeypatch, way):
    async def resolve_peer(_):
        raise PeerIdInvalid

    monkeypatch.setattr(client, "resolve_peer", resolve_peer)
    button = T.PageButton(text=plain("b"), type=T.InlineButtonTypeUserProfile(user_id=5))
    row = [T.PageBlockButtonRow(buttons=[button])] if way == "rich_message" else []
    blocks, users = await send_again(client, T.PageBlockParagraph(text=T.TextMentionName(text=plain("Ana"), user_id=5)),
                                     *row, way=way)

    assert same(blocks[0].text, T.TextUrl(text=plain("Ana"), url="tg://user?id=5", webpage_id=0)) and not users

    if row:
        assert same(blocks[1].buttons[0].type, T.InlineButtonTypeUrl(url="tg://user?id=5"))


@both_ways
@pytest.mark.asyncio
async def test_blocks_the_app_does_not_know_become_dividers(client, way):
    blocks, _ = await send_again(client, T.PageBlockUnsupported(), T.PageBlockDetails(
        title=plain("t"), blocks=[T.PageBlockUnsupported()]), way=way)

    assert same(blocks[0], T.PageBlockDivider()) and same(blocks[1].blocks, [T.PageBlockDivider()])


@pytest.mark.asyncio
async def test_every_method_sends_received_messages_in_their_input_form(client):
    message = received(T.PageBlockParagraph(text=T.TextHashtag(text=plain("#tag"))))
    translated = T.messages.TranslatedRichMessage(result=[])
    client.responses = [sent_channel_message(), sent_channel_message(), sent_ephemeral(), True, translated]

    await client.send_rich_message(CHANNEL_ID, rich_message=message)
    await client.edit_rich_message(CHANNEL_ID, 9, rich_message=message)
    await client.send_ephemeral_message(CHANNEL_ID, USER_ID, rich_message=message)
    await client.send_rich_message_draft(USER_ID, 1, rich_message=message)
    await client.translate_rich_message("en", rich_message=message)
    inline = await types.InputRichMessageContent(rich_message=message).write(client, None)

    requests = client.requests
    sent = [requests[0].rich_message, requests[1].rich_message, requests[2].rich_message,
            requests[3].action.rich_message, requests[4].text[0], inline.rich_message]
    assert all(same(m.blocks, [T.PageBlockParagraph(text=plain("#tag"))]) for m in sent)


# ---------------------------------------------------------------------------------------------------------------
# Inline query buttons that limit the kinds of chat
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kwargs, expected", [
    ({"allow_user_chats": True}, [T.InlineQueryPeerTypePM()]),
    ({"allow_bot_chats": True}, [T.InlineQueryPeerTypeBotPM()]),
    ({"allow_group_chats": True}, [T.InlineQueryPeerTypeChat(), T.InlineQueryPeerTypeMegagroup()]),
    ({"allow_channel_chats": True}, [T.InlineQueryPeerTypeBroadcast()]),
    ({"allow_same_bot_chat": True}, [T.InlineQueryPeerTypeSameBotPM()]),
])
@pytest.mark.asyncio
async def test_chosen_chat_buttons(client, kwargs, expected):
    chosen = types.SwitchInlineQueryChosenChat("cats", **kwargs)
    button_type = T.InlineButtonTypeSwitchInline(query="cats", peer_types=expected)

    rich = await types.RichButton("x", switch_inline_query_chosen_chat=chosen).write(client)
    keyboard = await types.InlineKeyboardButton("x", switch_inline_query_chosen_chat=chosen).write(client)
    assert wire(rich).type == wire(button_type) == wire(keyboard).type

    read = types.InlineKeyboardButton.read(wire(keyboard))
    assert read.switch_inline_query is None
    assert read.switch_inline_query_chosen_chat.query == "cats"
    for name in ("allow_user_chats", "allow_bot_chats", "allow_group_chats", "allow_channel_chats",
                 "allow_same_bot_chat"):
        assert getattr(read.switch_inline_query_chosen_chat, name) is (name in kwargs)


def test_chosen_chat_needs_a_kind():
    with pytest.raises(ValueError):
        types.SwitchInlineQueryChosenChat("cats")


def test_inline_buttons_without_known_kinds_are_read_as_before():
    class NewPeerType:
        """A kind of chat of a newer layer."""

    for peer_types in ([], [NewPeerType()]):
        button = T.KeyboardInlineButton(text="x", type=T.InlineButtonTypeSwitchInline(query="q",
                                                                                     peer_types=peer_types))
        read = types.InlineKeyboardButton.read(button)
        assert read.switch_inline_query == "q" and read.switch_inline_query_chosen_chat is None


@pytest.mark.asyncio
async def test_received_text_keeps_its_style_when_sent_again(client):
    marked = T.TextMarked(text=plain("**not bold**"))
    paragraph, = received(T.PageBlockParagraph(text=marked)).rich_blocks

    assert await parse_rich_text(client, paragraph.text) == marked
    assert await parse_rich_text(client, ["See: ", paragraph.text]) == concat(plain("See:"), plain(" "), marked)
