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

from datetime import datetime
from io import BytesIO

import pytest

from pyrogram import enums, raw, types, utils
from pyrogram.file_id import FileId, FileType, ThumbnailSource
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
    # Buttons that are sent name the user with an access hash; InlineButtonTypeUserProfile is for received ones
    assert profile.type == T.InputInlineButtonTypeUserProfile(user_id=T.InputUser(user_id=USER_ID, access_hash=7))
    assert profile.style is None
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
# Photos
# ---------------------------------------------------------------------------------------------------------------

def photo_file_id(media_id=10):
    return FileId(file_type=FileType.PHOTO, dc_id=2, media_id=media_id, access_hash=11, file_reference=b"ref",
                  thumbnail_source=ThumbnailSource.THUMBNAIL, thumbnail_file_type=FileType.PHOTO,
                  thumbnail_size="x", volume_id=0, local_id=0).encode()


def input_photo(media_id=10):
    return T.InputPhoto(id=media_id, access_hash=11, file_reference=b"ref")


def uploaded_photo(media_id=10):
    """Telegram's answer to messages.UploadMedia for a photo."""
    return T.MessageMediaPhoto(photo=T.Photo(id=media_id, access_hash=11, file_reference=b"ref", date=1, dc_id=2,
                                             sizes=[T.PhotoSize(type="x", w=10, h=10, size=100)]))


@pytest.fixture
def saved_files(client, monkeypatch):
    """Record the files given to save_file instead of uploading them."""
    saved = []

    async def save_file(path, *args, **kwargs):
        if path is None:
            return None

        saved.append(path)
        return T.InputFile(id=1, parts=1, name="photo.jpg", md5_checksum="")

    monkeypatch.setattr(client, "save_file", save_file)
    return saved


async def write_message(client, *blocks, **kwargs):
    return wire(await types.InputRichMessage(blocks=list(blocks), **kwargs).write(client))


@pytest.mark.asyncio
async def test_photo_from_file_id_needs_no_upload(client):
    message = await write_message(client, types.RichPhoto(photo_file_id()))

    assert message.photos == [input_photo()] and client.requests == []
    block, = message.blocks
    assert isinstance(block, T.PageBlockPhoto) and block.photo_id == 10 and not block.spoiler
    assert block.caption == T.PageCaption(text=T.TextEmpty(), credit=T.TextEmpty())


@pytest.mark.asyncio
async def test_photo_caption_credit_and_spoiler(client):
    message = await write_message(
        client, types.RichPhoto(photo_file_id(), caption="<b>x</b> **y**", credit="<i>me</i>", has_spoiler=True),
        parse_mode=enums.ParseMode.HTML
    )

    block, = message.blocks
    assert block.spoiler is True
    assert block.caption == T.PageCaption(text=concat(T.TextBold(text=plain("x")), plain(" **y**")),
                                          credit=T.TextItalic(text=plain("me")))


@pytest.mark.asyncio
@pytest.mark.parametrize("is_bot", [True, False])
async def test_photo_from_local_file_is_uploaded(client, saved_files, tmp_path, is_bot):
    path = tmp_path / "photo.jpg"
    path.write_bytes(b"jpeg")
    client.me = types.User(id=BOT_ID, is_bot=is_bot)
    client.responses = [uploaded_photo(20)]

    message = await write_message(client, types.RichPhoto(str(path)))

    request, = client.requests
    assert isinstance(request, raw.functions.messages.UploadMedia)
    assert isinstance(request.peer, T.InputPeerSelf) and isinstance(request.media, T.InputMediaUploadedPhoto)
    assert saved_files == [str(path)]
    assert message.photos == [input_photo(20)] and message.blocks[0].photo_id == 20


@pytest.mark.asyncio
async def test_photo_from_file_object_is_uploaded(client, saved_files):
    file = BytesIO(b"jpeg")
    file.name = "photo.jpg"
    client.responses = [uploaded_photo()]

    message = await write_message(client, types.RichPhoto(file))

    assert saved_files == [file] and isinstance(client.requests[0].media, T.InputMediaUploadedPhoto)
    assert message.photos == [input_photo()]


@pytest.mark.asyncio
async def test_photo_from_url_is_fetched_by_telegram(client, saved_files):
    client.responses = [uploaded_photo()]

    message = await write_message(client, types.RichPhoto("https://example.com/a.jpg"))

    assert client.requests[0].media == T.InputMediaPhotoExternal(url="https://example.com/a.jpg")
    assert saved_files == [] and message.photos == [input_photo()]


@pytest.mark.asyncio
async def test_photo_rejects_other_file_ids_and_bad_strings(client):
    video = FileId(file_type=FileType.VIDEO, dc_id=2, media_id=1, access_hash=1, file_reference=b"ref").encode()

    for value in (video, "missing.jpg"):
        with pytest.raises(ValueError):
            await write_message(client, types.RichPhoto(value))


@pytest.mark.asyncio
async def test_photos_inside_other_blocks_are_attached(client):
    message = await write_message(
        client,
        types.RichDetails("More", [types.RichPhoto(photo_file_id(1))]),
        types.RichQuote(blocks=[types.RichPhoto(photo_file_id(2))]),
        types.RichList(["text", [types.RichDetails("Deep", [types.RichPhoto(photo_file_id(3))])]]),
        types.RichPhoto(photo_file_id(4)),
    )

    assert message.photos == [input_photo(i) for i in (1, 2, 3, 4)]


@pytest.mark.asyncio
async def test_photo_used_twice_is_attached_once(client):
    message = await write_message(client, types.RichPhoto(photo_file_id()), types.RichPhoto(photo_file_id()))

    assert [block.photo_id for block in message.blocks] == [10, 10] and message.photos == [input_photo()]


@pytest.mark.asyncio
async def test_photo_in_every_way_to_send_blocks(client):
    blocks = [types.RichPhoto(photo_file_id())]
    rich = types.InputRichMessage(blocks=blocks)
    client.responses = [sent_channel_message(), sent_channel_message(), sent_ephemeral()]

    await client.send_rich_message(CHANNEL_ID, blocks=blocks)
    await client.edit_rich_message(CHANNEL_ID, 9, blocks=blocks)
    await client.send_ephemeral_message(CHANNEL_ID, USER_ID, rich_message=rich)
    inline = await types.InputRichMessageContent(blocks=blocks).write(client, None)

    for request in (*client.requests, inline):
        assert request.rich_message.photos == [input_photo()]


# ---------------------------------------------------------------------------------------------------------------
# Videos
# ---------------------------------------------------------------------------------------------------------------

def video_file_id(media_id=30):
    return FileId(file_type=FileType.VIDEO, dc_id=2, media_id=media_id, access_hash=11,
                  file_reference=b"ref").encode()


def input_document(media_id=30):
    return T.InputDocument(id=media_id, access_hash=11, file_reference=b"ref")


def uploaded_video(media_id=30):
    """Telegram's answer to messages.UploadMedia for a video."""
    return T.MessageMediaDocument(document=T.Document(id=media_id, access_hash=11, file_reference=b"ref", date=1,
                                                      mime_type="video/mp4", size=4, dc_id=2, attributes=[]))


@pytest.mark.asyncio
async def test_video_from_file_id_needs_no_upload(client):
    message = await write_message(client, types.RichVideo(video_file_id()))

    assert message.documents == [input_document()] and not message.photos and client.requests == []
    block, = message.blocks
    assert isinstance(block, T.PageBlockVideo) and block.video_id == 30 and not block.spoiler
    assert block.caption == T.PageCaption(text=T.TextEmpty(), credit=T.TextEmpty())


@pytest.mark.asyncio
async def test_video_caption_credit_and_spoiler(client):
    message = await write_message(
        client, types.RichVideo(video_file_id(), caption="<b>x</b> **y**", credit="<i>me</i>", has_spoiler=True),
        parse_mode=enums.ParseMode.HTML
    )

    block, = message.blocks
    assert block.spoiler is True
    assert block.caption == T.PageCaption(text=concat(T.TextBold(text=plain("x")), plain(" **y**")),
                                          credit=T.TextItalic(text=plain("me")))


@pytest.mark.asyncio
@pytest.mark.parametrize("is_bot", [True, False])
async def test_video_from_local_file_is_uploaded(client, saved_files, tmp_path, is_bot):
    path = tmp_path / "clip.webm"
    path.write_bytes(b"webm")
    client.me = types.User(id=BOT_ID, is_bot=is_bot)
    client.responses = [uploaded_video(31)]

    message = await write_message(client, types.RichVideo(str(path), duration=5, width=640, height=360,
                                                          thumb="thumb.jpg"))

    request, = client.requests
    assert isinstance(request, raw.functions.messages.UploadMedia) and isinstance(request.peer, T.InputPeerSelf)
    assert sorted(saved_files) == sorted([str(path), "thumb.jpg"])

    media = request.media
    assert isinstance(media, T.InputMediaUploadedDocument)
    assert media.mime_type == "video/webm" and media.thumb is not None
    assert media.attributes == [
        T.DocumentAttributeVideo(supports_streaming=True, duration=5, w=640, h=360),
        T.DocumentAttributeFilename(file_name="clip.webm"),
    ]
    assert message.documents == [input_document(31)] and message.blocks[0].video_id == 31


@pytest.mark.asyncio
async def test_video_from_file_object_is_uploaded_without_its_local_path(client, saved_files):
    file = BytesIO(b"mp4")
    file.name = "/home/me/clip.mp4"
    client.responses = [uploaded_video()]

    message = await write_message(client, types.RichVideo(file))

    media = client.requests[0].media
    assert saved_files == [file] and media.thumb is None and media.mime_type == "video/mp4"
    assert media.attributes[1] == T.DocumentAttributeFilename(file_name="clip.mp4")
    assert message.documents == [input_document()]


@pytest.mark.asyncio
async def test_video_from_url_is_fetched_by_telegram(client, saved_files):
    client.responses = [uploaded_video()]

    message = await write_message(client, types.RichVideo("https://example.com/a.mp4"))

    assert client.requests[0].media == T.InputMediaDocumentExternal(url="https://example.com/a.mp4")
    assert saved_files == [] and message.documents == [input_document()]


@pytest.mark.asyncio
async def test_video_rejects_other_file_ids_and_bad_strings(client):
    for value in (photo_file_id(), "missing.mp4"):
        with pytest.raises(ValueError):
            await write_message(client, types.RichVideo(value))


@pytest.mark.asyncio
async def test_photos_and_videos_are_attached_separately(client):
    # The photo and the first video share an ID: they are still two different files
    message = await write_message(
        client,
        types.RichPhoto(photo_file_id(1)),
        types.RichDetails("More", [types.RichVideo(video_file_id(1)), types.RichPhoto(photo_file_id(2))]),
        types.RichQuote(blocks=[types.RichList([[types.RichVideo(video_file_id(3))]])]),
        types.RichVideo(video_file_id(1)),
    )

    assert message.photos == [input_photo(1), input_photo(2)]
    assert message.documents == [input_document(1), input_document(3)]


# ---------------------------------------------------------------------------------------------------------------
# GIFs, audios and documents
# ---------------------------------------------------------------------------------------------------------------

def file_id(file_type, media_id=40):
    return FileId(file_type=file_type, dc_id=2, media_id=media_id, access_hash=11, file_reference=b"ref").encode()


CAPTION = T.PageCaption(text=T.TextBold(text=plain("x")), credit=T.TextItalic(text=plain("me")))

# Name of the type, type of its file_ids, raw block it becomes
FILE_BLOCKS = [
    ("RichAnimation", FileType.ANIMATION, T.PageBlockVideo(video_id=40, caption=CAPTION, autoplay=True, loop=True)),
    ("RichAudio", FileType.AUDIO, T.PageBlockAudio(audio_id=40, caption=CAPTION)),
    ("RichDocument", FileType.DOCUMENT, T.PageBlockDocument(document_id=40, caption=CAPTION)),
    ("RichVoice", FileType.VOICE, T.PageBlockAudio(audio_id=40, caption=CAPTION)),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("name, file_type, block", FILE_BLOCKS)
async def test_file_block_from_file_id_needs_no_upload(client, name, file_type, block):
    message = await write_message(
        client, getattr(types, name)(file_id(file_type), caption="**x**", credit="__me__")
    )

    assert message.blocks == [wire(block)]
    assert message.documents == [input_document(40)] and not message.photos and client.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize("name, file_type, block", FILE_BLOCKS)
async def test_file_block_from_url_is_fetched_by_telegram(client, saved_files, name, file_type, block):
    client.responses = [uploaded_video(40)]

    message = await write_message(client, getattr(types, name)("https://example.com/file"))

    assert client.requests[0].media == T.InputMediaDocumentExternal(url="https://example.com/file")
    assert saved_files == [] and message.documents == [input_document(40)]


@pytest.mark.asyncio
@pytest.mark.parametrize("name, file_type, block", FILE_BLOCKS)
async def test_file_block_rejects_other_file_ids_and_bad_strings(client, name, file_type, block):
    for value in (video_file_id(), "missing.bin"):
        with pytest.raises(ValueError):
            await write_message(client, getattr(types, name)(value))


async def upload_block(client, tmp_path, name, build):
    """Send a block with a new local file and return the media uploaded for it."""
    path = tmp_path / name
    path.write_bytes(b"data")
    client.responses = [uploaded_video(40)]

    message = await write_message(client, build(str(path)))

    request, = client.requests
    assert isinstance(request, raw.functions.messages.UploadMedia)
    assert message.documents == [input_document(40)]
    return request.media


@pytest.mark.asyncio
async def test_animation_spoiler(client):
    message = await write_message(client, types.RichAnimation(file_id(FileType.ANIMATION), has_spoiler=True))

    assert message.blocks[0].spoiler is True


@pytest.mark.asyncio
async def test_animation_is_uploaded_as_a_gif(client, saved_files, tmp_path):
    media = await upload_block(client, tmp_path, "cat.gif", lambda path: types.RichAnimation(
        path, duration=3, width=320, height=240, thumb="thumb.jpg"))

    assert media.mime_type == "image/gif" and media.thumb is not None and media.nosound_video is True
    assert media.attributes == [
        T.DocumentAttributeVideo(supports_streaming=True, duration=3, w=320, h=240),
        T.DocumentAttributeAnimated(),
        T.DocumentAttributeFilename(file_name="cat.gif"),
    ]


@pytest.mark.asyncio
async def test_audio_is_uploaded_as_music(client, saved_files, tmp_path):
    media = await upload_block(client, tmp_path, "song.mp3", lambda path: types.RichAudio(
        path, duration=200, performer="Ana", title="Song", thumb="thumb.jpg"))

    assert media.mime_type == "audio/mpeg" and media.thumb is not None
    assert media.attributes == [
        T.DocumentAttributeAudio(duration=200, performer="Ana", title="Song"),
        T.DocumentAttributeFilename(file_name="song.mp3"),
    ]


@pytest.mark.asyncio
async def test_voice_is_uploaded_as_a_voice_message(client, saved_files, tmp_path):
    media = await upload_block(client, tmp_path, "note.ogg", lambda path: types.RichVoice(path, duration=7))

    assert media.mime_type == "audio/ogg"
    assert media.attributes == [
        T.DocumentAttributeAudio(duration=7, voice=True),
        T.DocumentAttributeFilename(file_name="note.ogg"),
    ]


@pytest.mark.asyncio
async def test_document_stays_a_file_whatever_it_holds(client, saved_files, tmp_path):
    # Without force_file Telegram turns a video sent as a document into a video
    media = await upload_block(client, tmp_path, "movie.mp4", lambda path: types.RichDocument(path, thumb="t.jpg"))

    assert media.force_file is True and media.mime_type == "video/mp4" and media.thumb is not None
    assert media.attributes == [T.DocumentAttributeFilename(file_name="movie.mp4")]


@pytest.mark.asyncio
async def test_document_with_an_unknown_type(client, saved_files, tmp_path):
    media = await upload_block(client, tmp_path, "data.unknownext", types.RichDocument)

    assert media.mime_type == "application/octet-stream" and media.thumb is None


# ---------------------------------------------------------------------------------------------------------------
# Collages, slideshows, maps, anchors, pull quotes and the thinking placeholder
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("name, raw_type", [("RichCollage", T.PageBlockCollage),
                                            ("RichSlideshow", T.PageBlockSlideshow)])
async def test_groups_of_media(client, name, raw_type):
    message = await write_message(client, getattr(types, name)(
        [types.RichPhoto(photo_file_id(1)), types.RichVideo(video_file_id(2))], caption="**x**", credit="__me__"
    ))

    group, = message.blocks
    assert isinstance(group, raw_type) and group.caption == CAPTION
    assert group.items[0].photo_id == 1 and group.items[1].video_id == 2
    assert message.photos == [input_photo(1)] and message.documents == [input_document(2)]


@pytest.mark.asyncio
async def test_map(client):
    block = await write(client, types.RichMap(41.5, 12.25, zoom=14, width=600, height=300, caption="**x**",
                                              credit="__me__"))
    assert block == wire(T.InputPageBlockMap(geo=T.InputGeoPoint(lat=41.5, long=12.25), zoom=14, w=600, h=300,
                                             caption=CAPTION))

    # Like the Bot API, values that aren't given are left to Telegram
    default = await write(client, types.RichMap(1.0, 2.0))
    assert (default.zoom, default.w, default.h) == (0, 0, 0)


@pytest.mark.asyncio
async def test_anchor_and_links_to_it(client):
    assert await write(client, types.RichAnchor("rules")) == T.PageBlockAnchor(name="rules")

    link = T.PageBlockParagraph(text=T.TextUrl(text=plain("Rules"), url="#rules", webpage_id=0))
    assert await write(client, types.RichParagraph("[Rules](#rules)")) == link
    assert await write(client, types.RichParagraph('<a href="#rules">Rules</a>')) == link


@pytest.mark.asyncio
async def test_pull_quote_and_thinking(client):
    assert await write(client, types.RichPullQuote("**x**", credit="me")) == T.PageBlockPullquote(
        text=T.TextBold(text=plain("x")), caption=plain("me")
    )
    assert await write(client, types.RichThinking("Searching...")) == T.PageBlockThinking(text=plain("Searching..."))


# ---------------------------------------------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------------------------------------------

def cell(text=None, **kwargs):
    return wire(T.PageTableCell(text=plain(text) if text else None, **kwargs))


@pytest.mark.asyncio
async def test_table_of_texts(client):
    table = await write(client, types.RichTable([["Name", "**Year**"], ["Avatar", 2009], ["", None]]))

    assert table.title == T.TextEmpty() and not (table.bordered or table.striped or table.compact)
    assert [row.cells for row in table.rows] == [
        [cell("Name"), wire(T.PageTableCell(text=T.TextBold(text=plain("Year"))))],
        [cell("Avatar"), cell("2009")],
        [cell(), cell()],
    ]


@pytest.mark.asyncio
async def test_table_look_and_header(client):
    table = await write(client, types.RichTable(
        [["A", types.RichTableCell("B")], ["c", "d"]], title="**T**", has_header=True,
        is_bordered=True, is_striped=True, is_compact=True
    ))

    assert table.title == T.TextBold(text=plain("T"))
    assert table.bordered is True and table.striped is True and table.compact is True
    assert [c.header or None for row in table.rows for c in row.cells] == [True, True, None, None]


@pytest.mark.asyncio
async def test_table_cells(client):
    H, V = enums.RichBlockAlignment, enums.RichVerticalAlignment
    table = await write(client, types.RichTable([[
        types.RichTableCell("wide", colspan=2, rowspan=3, is_header=True),
        types.RichTableCell("a", alignment=H.CENTER, vertical_alignment=V.MIDDLE),
        types.RichTableCell("b", alignment=H.RIGHT, vertical_alignment=V.BOTTOM),
        types.RichTableCell("c", alignment=H.LEFT, vertical_alignment=V.TOP, colspan=1, rowspan=1),
        types.RichTableCell(),
    ]]))

    assert table.rows[0].cells == [
        cell("wide", colspan=2, rowspan=3, header=True),
        cell("a", align_center=True, valign_middle=True),
        cell("b", align_right=True, valign_bottom=True),
        cell("c"),
        cell(),
    ]


# ---------------------------------------------------------------------------------------------------------------
# List items
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_checklist(client):
    bullets = await write(client, types.RichList([
        types.RichListItem("**done**", is_checked=True),
        types.RichListItem("open", is_checked=False),
        types.RichListItem(blocks=[types.RichDivider()], is_checked=True),
        types.RichListItem("plain"),
    ]))

    assert bullets == wire(T.PageBlockList(items=[
        T.PageListItemText(text=T.TextBold(text=plain("done")), checkbox=True, checked=True),
        T.PageListItemText(text=plain("open"), checkbox=True),
        T.PageListItemBlocks(blocks=[T.PageBlockDivider()], checkbox=True, checked=True),
        T.PageListItemText(text=plain("plain")),
    ]))


@pytest.mark.asyncio
async def test_numbering_of_ordered_lists(client):
    numbered = await write(client, types.RichList(
        ["a", types.RichListItem("b", value=7, style=enums.RichListStyle.LOWER_ALPHA, is_checked=False)],
        is_ordered=True, style=enums.RichListStyle.UPPER_ROMAN, is_reversed=True
    ))

    assert numbered == wire(T.PageBlockOrderedList(items=[
        T.PageListOrderedItemText(text=plain("a")),
        T.PageListOrderedItemText(text=plain("b"), value=7, type="a", checkbox=True),
    ], type="I", reversed=True))
    assert [s.value for s in enums.RichListStyle] == ["1", "a", "A", "i", "I"]


def test_list_item_needs_a_text_or_blocks():
    for kwargs in ({}, {"text": "a", "blocks": [types.RichDivider()]}):
        with pytest.raises(ValueError):
            types.RichListItem(**kwargs)


@pytest.mark.asyncio
async def test_files_in_list_items_are_attached(client):
    message = await write_message(client, types.RichList([types.RichListItem(blocks=[
        types.RichPhoto(photo_file_id())])]))

    assert message.photos == [input_photo()]


# ---------------------------------------------------------------------------------------------------------------
# Texts made of pieces
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_text_made_of_pieces_keeps_its_spaces(client):
    S = enums.RichTextStyle
    paragraph = await write(client, types.RichParagraph([
        "Water is **H**", types.RichText("2", S.SUBSCRIPT), "O, area in m", types.RichText("2", S.SUPERSCRIPT),
        " is ", types.RichText("**new**", S.MARKED), "  ", types.RichMath("e=mc^2"), T.TextItalic(text=plain("!"))
    ]))

    assert paragraph.text == concat(
        plain("Water is "), T.TextBold(text=plain("H")),
        T.TextSubscript(text=plain("2")), plain("O, area in m"), T.TextSuperscript(text=plain("2")),
        plain(" "), plain("is"), plain(" "), T.TextMarked(text=T.TextBold(text=plain("new"))), plain("  "),
        T.TextMath(source="e=mc^2"), T.TextItalic(text=plain("!")),
    )


@pytest.mark.asyncio
async def test_text_pieces_nest_and_can_be_anchors(client):
    note = types.RichText(["See ", types.RichText("1", enums.RichTextStyle.SUPERSCRIPT)], anchor="note-1")
    assert await parse_rich_text(client, note) == T.TextAnchor(
        text=concat(plain("See"), plain(" "), T.TextSuperscript(text=plain("1"))), name="note-1"
    )

    both = types.RichText("x", enums.RichTextStyle.MARKED, anchor="a")
    assert await parse_rich_text(client, both) == T.TextAnchor(text=T.TextMarked(text=plain("x")), name="a")


@pytest.mark.asyncio
async def test_text_with_its_own_parse_mode(client):
    # A name typed by a user must not format the text around it
    name = "**Ana** <b>__x__</b>"
    heading = await write(client, types.RichHeading(types.RichText(f"Hey {name}", parse_mode=enums.ParseMode.DISABLED)))
    assert heading == T.PageBlockHeading1(text=plain(f"Hey {name}"))

    pieces = ["**Hey** ", types.RichText([name, " "], enums.RichTextStyle.MARKED, parse_mode=enums.ParseMode.DISABLED),
              "**!**"]
    assert await parse_rich_text(client, pieces, enums.ParseMode.MARKDOWN) == concat(
        T.TextBold(text=plain("Hey")), plain(" "), T.TextMarked(text=concat(plain(name), plain(" "))),
        T.TextBold(text=plain("!"))
    )


@pytest.mark.asyncio
async def test_inline_query_login_and_disabled_buttons(client):
    row = await write(client, types.RichButtonRow([
        types.RichButton("Share", switch_inline_query="cats"),
        types.RichButton("Share empty", switch_inline_query=""),
        types.RichButton("Search here", switch_inline_query_current_chat="cats"),
        types.RichButton("Log in", login_url=types.LoginUrl(url="https://e.com", forward_text="Open",
                                                            request_write_access=True)),
        types.RichButton("Off", is_disabled=True),
    ]))

    assert [button.type for button in row.buttons] == [wire(t) for t in (
        T.InlineButtonTypeSwitchInline(query="cats"),
        T.InlineButtonTypeSwitchInline(query=""),
        T.InlineButtonTypeSwitchInline(query="cats", same_peer=True),
        T.InputInlineButtonTypeUrlAuth(url="https://e.com", fwd_text="Open", request_write_access=True,
                                       bot=T.InputUserSelf()),
        T.InlineButtonTypeDisabled(),
    )]

    with pytest.raises(ValueError):
        types.RichButton("x", is_disabled=False)


@pytest.mark.asyncio
async def test_button_inside_a_text(client):
    button = types.RichButton("**Go**", url="https://e.com", style=enums.ButtonStyle.LINK)

    assert wire(await parse_rich_text(client, button)) == wire(T.TextButton(
        text=T.TextBold(text=plain("Go")), type=T.InlineButtonTypeUrl(url="https://e.com"),
        style=T.RichButtonStyle(link=True)
    ))


@pytest.mark.asyncio
async def test_date_inside_a_text(client):
    date = datetime.fromtimestamp(1647531900)

    assert wire(await parse_rich_text(client, types.RichDate("tomorrow", date, "wDT"))) == wire(T.TextDate(
        text=plain("tomorrow"), date=1647531900, day_of_week=True, long_date=True, long_time=True
    ))
    assert wire(await parse_rich_text(client, types.RichDate("x", date, "dt"))) == wire(T.TextDate(
        text=plain("x"), date=1647531900, short_date=True, short_time=True
    ))
    assert wire(await parse_rich_text(client, types.RichDate("x", date, "r"))) == wire(T.TextDate(
        text=plain("x"), date=1647531900, relative=True
    ))
    assert wire(await parse_rich_text(client, types.RichDate("x", date))) == wire(T.TextDate(
        text=plain("x"), date=1647531900
    ))

    for bad in ("z", "rt", "dD", "Tt"):
        with pytest.raises(ValueError):
            types.RichDate("x", date, bad)


@pytest.mark.asyncio
async def test_block_used_as_a_text_is_refused(client):
    for text in (types.RichDivider(), ["a", types.RichParagraph("b")]):
        with pytest.raises(TypeError):
            await parse_rich_text(client, text)


# ---------------------------------------------------------------------------------------------------------------
# Files of HTML and Markdown messages
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_media_of_html_and_markdown(client):
    media = {"cat": types.RichPhoto(photo_file_id(1)), "clip": types.RichVideo(video_file_id(2))}
    files = [T.InputRichFilePhoto(id="cat", photo=input_photo(1)),
             T.InputRichFileDocument(id="clip", document=input_document(2))]

    html = await types.InputRichMessage(html='<img src="tg://photo?id=cat"/>', media=media).write(client)
    assert wire(html) == wire(T.InputRichMessageHTML(html='<img src="tg://photo?id=cat"/>', files=files))

    markdown = await types.InputRichMessage(markdown="![](tg://video?id=clip)", media=media).write(client)
    assert wire(markdown) == wire(T.InputRichMessageMarkdown(markdown="![](tg://video?id=clip)", files=files))


@pytest.mark.asyncio
async def test_media_is_checked(client):
    with pytest.raises(ValueError):
        types.InputRichMessage(blocks=[types.RichDivider()], media={"a": types.RichPhoto("x")})

    with pytest.raises(TypeError):
        await types.InputRichMessage(html="x", media={"a": types.RichDivider()}).write(client)


# ---------------------------------------------------------------------------------------------------------------
# Drafts and inline messages
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_send_rich_message_draft(client):
    assert await client.send_rich_message_draft(USER_ID, 5, blocks=[types.RichThinking("Hm")]) is True
    await client.send_rich_message_draft(USER_ID, 5, markdown="# x", message_thread_id=3, can_stop=True,
                                         keep_on_stop=True)

    first, second = client.requests
    assert isinstance(first, raw.functions.messages.SetTyping) and first.top_msg_id is None
    assert first.peer == T.InputPeerUser(user_id=USER_ID, access_hash=7)
    assert wire(first.action) == wire(T.InputSendMessageRichMessageDraftAction(
        random_id=5, rich_message=T.InputRichMessage(blocks=[T.PageBlockThinking(text=plain("Hm"))])))
    assert second.top_msg_id == 3 and second.action.can_stop is True and second.action.keep_on_stop is True
    assert second.action.rich_message == T.InputRichMessageMarkdown(markdown="# x")

    with pytest.raises(ValueError):
        await client.send_rich_message_draft(USER_ID, 0, markdown="x")


@pytest.mark.asyncio
async def test_edit_inline_rich_message(client, monkeypatch):
    requests = []

    class Session:
        async def invoke(self, query, **kwargs):
            requests.append(wire(query))
            return True

    async def get_session(_, dc_id):
        assert dc_id == 2
        return Session()

    monkeypatch.setattr("pyrogram.methods.messages.edit_inline_rich_message.get_session", get_session)
    message_id = T.InputBotInlineMessageID64(dc_id=2, owner_id=USER_ID, id=9, access_hash=1)
    packed = utils.pack_inline_message_id(message_id)

    assert await client.edit_inline_rich_message(packed, blocks=[types.RichHeading("New")]) is True

    request, = requests
    assert isinstance(request, raw.functions.messages.EditInlineBotMessage) and request.id == message_id
    assert request.message is None
    assert request.rich_message == wire(T.InputRichMessage(blocks=[T.PageBlockHeading1(text=plain("New"))]))


# ---------------------------------------------------------------------------------------------------------------
# Where new files are uploaded: Telegram refuses uploads of bots that aren't for a chat
# ---------------------------------------------------------------------------------------------------------------

FILES_IN_BLOCKS = {
    "photo": lambda file: types.InputRichMessage(blocks=[types.RichPhoto(file)]),
    "url": lambda file: types.InputRichMessage(blocks=[types.RichPhoto("https://e.com/a.jpg")]),
    "nested": lambda file: types.InputRichMessage(blocks=[types.RichDetails("t", [types.RichQuote(blocks=[
        types.RichCollage([types.RichPhoto(file)])]), types.RichList([types.RichListItem(blocks=[
            types.RichPhoto(file)])])])]),
    "media": lambda file: types.InputRichMessage(html="x", media={"a": types.RichPhoto(file)}),
}


def upload_peers(client):
    """The peers files were uploaded for, with their types: == doesn't look at those."""
    return [(type(r.peer).__name__, getattr(r.peer, "channel_id", getattr(r.peer, "user_id", None)))
            for r in client.requests if isinstance(r, raw.functions.messages.UploadMedia)]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", FILES_IN_BLOCKS)
async def test_files_are_uploaded_for_the_chat_of_the_message(client, saved_files, kind):
    client.me = types.User(id=BOT_ID, is_bot=True)
    uploads = 2 if kind == "nested" else 1
    rich = FILES_IN_BLOCKS[kind](BytesIO(b"jpeg"))
    group, private = ("InputPeerChannel", CHANNEL_RAW_ID), ("InputPeerUser", USER_ID)

    for send, answer, peer in (
        (lambda: client.send_rich_message(CHANNEL_ID, rich_message=rich), sent_channel_message(), group),
        (lambda: client.edit_rich_message(CHANNEL_ID, 9, rich_message=rich), sent_channel_message(), group),
        (lambda: client.send_ephemeral_message(CHANNEL_ID, USER_ID, rich_message=rich), sent_ephemeral(), group),
        (lambda: client.edit_ephemeral_message(CHANNEL_ID, USER_ID, 5, rich_message=rich), updates(), group),
        (lambda: client.send_rich_message_draft(USER_ID, 1, rich_message=rich), True, private),
    ):
        client.requests.clear()
        client.responses = [uploaded_photo()] * uploads + [answer]
        await send()
        assert upload_peers(client) == [peer] * uploads


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["RichPhoto", "RichVideo", "RichAnimation", "RichAudio", "RichVoice", "RichDocument"])
async def test_every_file_block_is_uploaded_for_the_chat(client, saved_files, name):
    client.me = types.User(id=BOT_ID, is_bot=True)
    client.responses = [uploaded_photo() if name == "RichPhoto" else uploaded_video(), sent_channel_message()]

    await client.send_rich_message(CHANNEL_ID, blocks=[getattr(types, name)(BytesIO(b"data"))])

    assert upload_peers(client) == [("InputPeerChannel", CHANNEL_RAW_ID)]


@pytest.mark.asyncio
async def test_files_of_inline_results_are_uploaded_for_the_own_account(client, saved_files):
    client.me = types.User(id=BOT_ID, is_bot=True)
    client.responses = [uploaded_photo()]

    await types.InputRichMessageContent(blocks=[types.RichPhoto(BytesIO(b"jpeg"))]).write(client, None)

    assert upload_peers(client) == [("InputPeerSelf", None)]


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
async def test_sent_photo_can_be_reused_from_the_reply(client, saved_files):
    """Upload a banner once and reuse its file_id, without raw calls: Hawk Filter Bot's welcome does this."""
    photo = uploaded_photo(20).photo
    block = T.PageBlockPhoto(photo_id=20, caption=T.PageCaption(text=T.TextEmpty(), credit=T.TextEmpty()))
    sent = updates(
        T.UpdateNewEphemeralMessage(message=ephemeral(rich_message=T.RichMessage(blocks=[block], photos=[photo],
                                                                                 documents=[]))),
        users=[raw_user(), raw_user(BOT_ID, bot=True)], chats=[raw_channel()])
    file = BytesIO(b"jpeg")
    client.responses = [uploaded_photo(20), sent, sent]

    message = await client.send_ephemeral_message(CHANNEL_ID, USER_ID, rich_message=types.InputRichMessage(
        blocks=[types.RichPhoto(file)]))
    file_id = message.rich_message.photos[0].file_id

    await client.send_ephemeral_message(CHANNEL_ID, USER_ID, rich_message=types.InputRichMessage(
        blocks=[types.RichPhoto(file_id)]))

    assert saved_files == [file] and len(client.requests) == 3
    assert client.requests[2].rich_message.photos == [input_photo(20)]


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
