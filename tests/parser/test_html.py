#  Hawkgram - Telegram MTProto API Client Library for Python
#  Copyright (C) 2017-present Dan <https://github.com/delivrance>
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

import pytest

import pyrogram
from pyrogram.parser.html import HTML


# expected: the expected unparsed HTML
# text: original text without entities
# entities: message entities coming from the server

def test_html_unparse_bold():
    expected = "<b>bold</b>"
    text = "bold"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.BOLD, offset=0, length=4)])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_italic():
    expected = "<i>italic</i>"
    text = "italic"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.ITALIC, offset=0, length=6)])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_underline():
    expected = "<u>underline</u>"
    text = "underline"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.UNDERLINE, offset=0, length=9)])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_strike():
    expected = "<s>strike</s>"
    text = "strike"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.STRIKETHROUGH, offset=0, length=6)])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_spoiler():
    expected = "<spoiler>spoiler</spoiler>"
    text = "spoiler"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.SPOILER, offset=0, length=7)])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_url():
    expected = '<a href="https://pyrogram.org/">URL</a>'
    text = "URL"
    entities = pyrogram.types.List([pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.TEXT_LINK,
                                                                 offset=0, length=3, url='https://pyrogram.org/')])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_code():
    expected = '<code>code</code>'
    text = "code"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.CODE, offset=0, length=4)])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_pre():
    expected = """<pre language="python">for i in range(10):
    print(i)</pre>"""

    text = """for i in range(10):
    print(i)"""

    entities = pyrogram.types.List([pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.PRE, offset=0,
                                                                 length=32, language='python')])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_mixed():
    expected = "<b>aaaaaaa<i>aaa<u>bbbb</u></i></b><u><i>bbbbbbccc</i></u><u>ccccccc<s>ddd</s></u><s>ddddd<spoiler>dd" \
               "eee</spoiler></s><spoiler>eeeeeeefff</spoiler>ffff<code>fffggggggg</code>ggghhhhhhhhhh"
    text = "aaaaaaaaaabbbbbbbbbbccccccccccddddddddddeeeeeeeeeeffffffffffgggggggggghhhhhhhhhh"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.BOLD, offset=0, length=14),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.ITALIC, offset=7, length=7),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.UNDERLINE, offset=10, length=4),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.UNDERLINE, offset=14, length=9),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.ITALIC, offset=14, length=9),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.UNDERLINE, offset=23, length=10),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.STRIKETHROUGH, offset=30, length=3),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.STRIKETHROUGH, offset=33, length=10),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.SPOILER, offset=38, length=5),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.SPOILER, offset=43, length=10),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.CODE, offset=57, length=10)])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_escaped():
    expected = "<b>&lt;b&gt;bold&lt;/b&gt;</b>"
    text = "<b>bold</b>"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.BOLD, offset=0, length=11)])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_escaped_nested():
    expected = "<b>&lt;b&gt;bold <u>&lt;u&gt;underline&lt;/u&gt;</u> bold&lt;/b&gt;</b>"
    text = "<b>bold <u>underline</u> bold</b>"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.BOLD, offset=0, length=33),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.UNDERLINE, offset=8, length=16)])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_no_entities():
    expected = "text"
    text = "text"
    entities = []

    assert HTML.unparse(text=text, entities=entities) == expected


# Text from other users must stay literal when the unparsed HTML is sent again with HTML parsing

def test_html_unparse_escapes_text_without_entities():
    expected = "&lt;b&gt;not bold&lt;/b&gt; &amp; &lt;a href=\"tg://user?id=1\"&gt;x&lt;/a&gt;"
    text = "<b>not bold</b> & <a href=\"tg://user?id=1\">x</a>"

    assert HTML.unparse(text=text, entities=pyrogram.types.List()) == expected
    assert HTML.unparse(text=text, entities=None) == expected


def test_html_unparse_escapes_text_outside_entities():
    expected = "&lt;i&gt;a&lt;/i&gt; <b>bold</b> &lt;b&gt;x&lt;/b&gt;"
    text = "<i>a</i> bold <b>x</b>"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.BOLD, offset=9, length=4)])

    assert HTML.unparse(text=text, entities=entities) == expected


def test_html_unparse_escapes_attributes():
    language = 'x"><a href="tg://user?id=1">'
    url = 'https://example.com/"><b>'
    text = "code link"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.PRE, offset=0, length=4,
                                      language=language),
         pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.TEXT_LINK, offset=5, length=4, url=url)])

    expected = (
        '<pre language="x&quot;&gt;&lt;a href=&quot;tg://user?id=1&quot;&gt;">code</pre> '
        '<a href="https://example.com/&quot;&gt;&lt;b&gt;">link</a>'
    )

    assert HTML.unparse(text=text, entities=entities) == expected


@pytest.mark.asyncio
async def test_html_unparse_round_trips_markup_in_text():
    language = 'x"><a href="tg://user?id=1">'
    text = "<b>a</b> code \U0001f600 <i>"
    entities = pyrogram.types.List(
        [pyrogram.types.MessageEntity(type=pyrogram.enums.MessageEntityType.PRE, offset=9, length=4,
                                      language=language)])

    parsed = await HTML(None).parse(HTML.unparse(text=text, entities=entities))

    assert parsed["message"] == text
    assert [type(e) for e in parsed["entities"]] == [pyrogram.raw.types.MessageEntityPre]
    assert (parsed["entities"][0].offset, parsed["entities"][0].length) == (9, 4)
    assert parsed["entities"][0].language == language


@pytest.mark.asyncio
@pytest.mark.parametrize("html, expected", [
    # A ">" in the text was taken for the end of the first tag, and the space after it was stripped
    ("<b>5 > 3</b>", "5 > 3"),
    ("<blockquote>quote > x</blockquote>", "quote > x"),
    # A closing tag followed by more text was taken for the last one, and the space before it was stripped
    ("<i><b>x </b>c</i>", "x c"),
    # Whitespace around the tags at the beginning and the end is still stripped
    ("  <b>  bold</b>  ", "bold"),
    ("<b> <i> both </i> </b> ", "both"),
    # Without tags there, the text is left as it is
    ("  plain  ", "  plain  "),
])
async def test_html_parse_strips_only_whitespace_around_edge_tags(html, expected):
    assert (await HTML(None).parse(html))["message"] == expected


def test_html_edge_tag_stripping_is_linear():
    import time

    for text in [" " * 4096 + "</b", "<" + " " * 4095, "</b>" * 1024]:
        start = time.perf_counter()
        HTML.strip_around_edge_tags(text)

        assert time.perf_counter() - start < 0.5


@pytest.mark.parametrize("text, spans, expected", [
    ("\U0001F600 hi", [("BOLD", 0, 1)], '<b>\U0001f600</b> hi'),
    ("a \U0001F600 b", [("BOLD", 2, 1)], 'a <b>\U0001f600</b> b'),
    ("a \U0001F600 b", [("BOLD", 3, 1)], 'a <b>\U0001f600</b> b'),
    ("\U0001F600 hi", [("BOLD", 0, 1), ("ITALIC", 1, 4)], '<i><b>\U0001f600</b> hi</i>'),
], ids=["at-the-start", "first-half", "second-half", "nested"])
def test_html_unparse_entity_that_splits_an_emoji(text, spans, expected):
    # An emoji counts as two in Telegram's offsets. UnicodeDecodeError: reading such a message's text as HTML failed
    kinds = pyrogram.enums.MessageEntityType
    entities = [pyrogram.types.MessageEntity(type=kinds[kind], offset=offset, length=length)
                for kind, offset, length in spans]

    assert HTML.unparse(text, entities) == expected
    assert [(e.offset, e.length) for e in entities] == [span[1:] for span in spans]


@pytest.mark.asyncio
@pytest.mark.parametrize("tag", [
    "<emoji>", '<emoji id="">', '<emoji id="cat">', '<emoji id="5.5">', f'<emoji id="{2 ** 63}">', "<emoji id>"
])
async def test_html_custom_emoji_without_a_valid_id_is_plain_text(tag):
    # TypeError or ValueError: nothing was sent, e.g. when the text came from a user
    result = await HTML(None).parse(f"<b>a {tag}\U0001F525</emoji> b</b>")

    assert result["message"] == "a \U0001F525 b"
    assert result["entities"] == [pyrogram.raw.types.MessageEntityBold(offset=0, length=6)]


@pytest.mark.asyncio
async def test_html_custom_emoji_keeps_its_id():
    result = await HTML(None).parse('<emoji id="5368324170671202286">\U0001F525</emoji>')

    assert result["entities"] == [
        pyrogram.raw.types.MessageEntityCustomEmoji(offset=0, length=2, document_id=5368324170671202286)
    ]


@pytest.mark.asyncio
async def test_html_mention_with_an_impossible_user_id_is_plain_text():
    client = pyrogram.Client("test", api_id=1, api_hash="0" * 32, in_memory=True)
    await client.storage.open()
    client.is_connected = True

    result = await HTML(client).parse(f'<a href="tg://user?id={10 ** 30}">someone</a>')

    assert result == {"message": "someone", "entities": None}
