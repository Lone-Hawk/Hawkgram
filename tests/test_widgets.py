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

"""Offline tests for the high-level HTML widget API (Telegram API layer 237)."""

import gzip
import zlib

import pytest

import pyrogram
from pyrogram import enums, raw, types, utils
from pyrogram.dispatcher import Dispatcher
from pyrogram.types.messages_and_media.widget import MAX_WIDGET_HTML_SIZE, decode_widget_html

from .test_layer_229 import (
    BOT_ID, CHANNEL_ID, CHANNEL_RAW_ID, USER_ID, FakeClient, raw_channel, raw_user, updates, wire
)

T = raw.types

HTML = "<h3>Weather</h3><p>21 °C</p>"


def payload(html=HTML):
    return zlib.compress(html.encode(), 9)


def raw_widget(**kwargs):
    # public_data and public_data_hash share a flag: Telegram always sends both
    fields = dict(width=300, height=80, payload=payload(), public_data='{"temp": 21}', public_data_hash=5,
                  chat_data='{"me": 1}')
    fields.update(kwargs)
    return T.MessageMediaWidget(**fields)


def widget_message(media=None, message="Forecast", **kwargs):
    return wire(T.Message(id=10, peer_id=T.PeerChannel(channel_id=CHANNEL_RAW_ID), date=1, message=message,
                          media=media or raw_widget(), **kwargs))


@pytest.fixture
def client():
    return FakeClient()


# ---------------------------------------------------------------------------------------------------------------
# Payload decoding
# ---------------------------------------------------------------------------------------------------------------

def test_decode_widget_html_accepts_zlib_and_gzip():
    assert decode_widget_html(zlib.compress(HTML.encode())) == HTML
    assert decode_widget_html(gzip.compress(HTML.encode())) == HTML


@pytest.mark.parametrize("data", [
    b"",
    None,
    b"not compressed at all",
    zlib.compress(b"\xff\xfe invalid utf-8"),
    zlib.compress(b""),
])
def test_decode_widget_html_rejects_bad_payloads(data):
    assert decode_widget_html(data) is None


def test_decode_widget_html_stops_at_the_size_limit():
    # A small payload that would inflate far past the limit is rejected without inflating all of it
    bomb = zlib.compress(b"a" * (MAX_WIDGET_HTML_SIZE * 8), 9)
    assert len(bomb) < MAX_WIDGET_HTML_SIZE // 100

    assert decode_widget_html(bomb) is None
    assert decode_widget_html(zlib.compress(b"a" * MAX_WIDGET_HTML_SIZE)) == "a" * MAX_WIDGET_HTML_SIZE


# ---------------------------------------------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_widget_message_is_parsed(client):
    message = await types.Message._parse(
        client,
        widget_message(raw_widget(can_query=True, background_query=True, widget_id=77, is_copy=True),
                       entities=[T.MessageEntityBold(offset=0, length=8)]),
        {}, {CHANNEL_RAW_ID: raw_channel()}
    )

    assert message.media == enums.MessageMediaType.WIDGET
    widget = message.widget
    assert isinstance(widget, types.Widget)
    assert widget.html == HTML and (widget.width, widget.height) == (300, 80)
    assert widget.public_data == '{"temp": 21}' and widget.chat_data == '{"me": 1}'
    assert widget.widget_id == 77 and widget.is_copy is True
    assert widget.can_send_queries is True and widget.can_send_background_queries is True

    # The message text is the caption of the widget
    assert message.caption == "Forecast" and message.text is None
    assert message.caption_entities[0].type == enums.MessageEntityType.BOLD


@pytest.mark.asyncio
async def test_widget_without_optional_fields_is_parsed(client):
    message = await types.Message._parse(
        client, widget_message(T.MessageMediaWidget(width=0, height=0, payload=payload()), message=""),
        {}, {CHANNEL_RAW_ID: raw_channel()}
    )

    widget = message.widget
    assert widget.html == HTML and (widget.width, widget.height) == (0, 0)
    assert widget.public_data is None and widget.chat_data is None and widget.widget_id is None
    assert widget.is_copy is False and widget.can_send_queries is False


@pytest.mark.asyncio
async def test_widget_with_unreadable_payload_keeps_the_message(client):
    message = await types.Message._parse(
        client, widget_message(raw_widget(payload=b"garbage")), {}, {CHANNEL_RAW_ID: raw_channel()}
    )

    assert message.id == 10
    assert message.widget is None and message.media is None
    assert message.text == "Forecast"


@pytest.mark.asyncio
async def test_bot_profile_widget_in_get_chat():
    full = wire(T.users.UserFull(
        full_user=T.UserFull(
            id=BOT_ID, settings=T.PeerSettings(), notify_settings=T.PeerNotifySettings(), common_chats_count=0,
            bot_profile_widget=T.BotProfileWidget(payload=payload(), public_data="pub", public_data_hash=5,
                                                  chat_data="mine", can_query=True)
        ),
        chats=[], users=[raw_user(BOT_ID, bot=True)]
    ))

    chat = await types.Chat._parse_full(None, full)

    widget = chat.bot_profile_widget
    assert isinstance(widget, types.BotProfileWidget)
    assert widget.html == HTML and widget.public_data == "pub" and widget.chat_data == "mine"
    assert widget.can_send_queries is True and widget.can_send_background_queries is False

    assert types.BotProfileWidget._parse(None) is None
    assert types.BotProfileWidget._parse(T.BotProfileWidget(payload=b"garbage")) is None


# ---------------------------------------------------------------------------------------------------------------
# Bot methods
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_send_widget(client):
    client.responses = [updates(T.UpdateNewChannelMessage(message=widget_message(), pts=1, pts_count=1),
                                chats=[raw_channel()])]

    message = await client.send_widget(
        CHANNEL_ID, HTML, width=300, height=80, public_data='{"temp": 21}', chat_data='{"me": 1}',
        caption="**Forecast**", allow_queries=True, is_shared=True, show_caption_above_media=True,
        protect_content=True
    )

    request = client.requests[0]
    assert isinstance(request, raw.functions.messages.SendMedia)
    media = request.media
    assert isinstance(media, T.InputMediaWidget)
    assert media.html == HTML and (media.width, media.height) == (300, 80)
    assert media.public_data == '{"temp": 21}' and media.chat_data == '{"me": 1}'
    assert media.allow_queries is True and media.shared_widget is True
    assert request.invert_media is True and request.noforwards is True
    assert request.message == "Forecast" and request.entities[0] == T.MessageEntityBold(offset=0, length=8)

    assert message.widget.html == HTML


@pytest.mark.asyncio
async def test_send_shared_widget_by_id(client):
    client.responses = [updates(T.UpdateNewChannelMessage(message=widget_message(), pts=1, pts_count=1),
                                chats=[raw_channel()])]

    await client.send_widget(CHANNEL_ID, widget_id=77, chat_data="here")

    media = client.requests[0].media
    assert media == T.InputMediaWidgetId(widget_id=77, chat_data="here")
    assert client.requests[0].message == ""


@pytest.mark.asyncio
async def test_send_widget_needs_exactly_one_source(client):
    with pytest.raises(ValueError):
        await client.send_widget(CHANNEL_ID)

    with pytest.raises(ValueError):
        await client.send_widget(CHANNEL_ID, HTML, widget_id=77)

    assert client.requests == []


@pytest.mark.asyncio
async def test_edit_message_widget_data(client):
    client.responses = [updates()]

    assert await client.edit_message_widget_data(CHANNEL_ID, 10, public_data="new") is True

    request = client.requests[0]
    assert isinstance(request, raw.functions.messages.EditMessageWidgetData)
    assert request.id == 10 and request.public_data == "new" and request.chat_data is None

    with pytest.raises(ValueError):
        await client.edit_message_widget_data(CHANNEL_ID, 10)


@pytest.mark.asyncio
async def test_edit_inline_widget_data(client, monkeypatch):
    async def dc_id(value=None):
        return 4

    monkeypatch.setattr(client.storage, "dc_id", dc_id)
    inline_message_id = utils.pack_inline_message_id(T.InputBotInlineMessageID(dc_id=4, id=5, access_hash=6))

    assert await client.edit_inline_widget_data(inline_message_id, chat_data="mine") is True

    request = client.requests[0]
    assert isinstance(request, raw.functions.messages.EditInlineBotMessageWidgetData)
    assert request.id == T.InputBotInlineMessageID(dc_id=4, id=5, access_hash=6)
    assert request.chat_data == "mine" and request.public_data is None

    with pytest.raises(ValueError):
        await client.edit_inline_widget_data(inline_message_id)


@pytest.mark.asyncio
async def test_bot_widget_data_methods(client):
    assert await client.edit_widget_data(77, "shared", cache_time=60) is True
    assert await client.edit_widget_data(77, "shared") is True
    assert await client.answer_widget_query("123", '{"ok": true}') is True
    assert await client.answer_widget_query(124) is True
    assert await client.edit_bot_profile_widget_data("profile", cache_time=5) is True
    assert await client.edit_bot_profile_widget_chat_data(USER_ID, "for you") is True

    shared, shared_default, answer, empty_answer, profile, chat_data = client.requests
    assert shared == raw.functions.messages.EditWidgetData(widget_id=77, public_data="shared", cache_time=60)
    assert shared_default.cache_time is None
    assert answer == raw.functions.messages.SetBotWidgetQueryAnswer(query_id=123, result='{"ok": true}')
    assert empty_answer.query_id == 124 and empty_answer.result is None
    assert profile == raw.functions.bots.EditProfileWidgetData(public_data="profile", cache_time=5)
    assert chat_data.user_id == T.InputUser(user_id=USER_ID, access_hash=7) and chat_data.chat_data == "for you"


# ---------------------------------------------------------------------------------------------------------------
# User methods
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_widget_query_answer(client):
    client.responses = [T.messages.BotWidgetQueryAnswer(result="pong"), T.messages.BotWidgetQueryAnswer()]

    assert await client.get_widget_query_answer(CHANNEL_ID, 10, "ping", with_wallet=True) == "pong"
    assert await client.get_widget_query_answer(CHANNEL_ID, 10, b"\x00\x01") is None

    first, second = client.requests
    assert isinstance(first, raw.functions.messages.GetBotWidgetQueryAnswer)
    assert first.msg_id == 10 and first.data == b"ping"
    assert first.query_type == T.WidgetQueryTypeData(with_wallet=True)
    assert second.data == b"\x00\x01" and second.query_type.with_wallet is None


@pytest.mark.asyncio
async def test_get_widget_public_data(client):
    client.responses = [T.messages.WidgetPublicData(hash=99, data="pub", period=30),
                        T.messages.WidgetPublicDataNotModified(period=45)]

    fresh = await client.get_widget_public_data(CHANNEL_ID, 10)
    unchanged = await client.get_widget_public_data(CHANNEL_ID, 10, hash=99)

    assert (fresh.data, fresh.poll_period, fresh.hash) == ("pub", 30, 99)
    assert (unchanged.data, unchanged.poll_period, unchanged.hash) == (None, 45, None)
    assert client.requests[0].hash == 0 and client.requests[1].hash == 99


@pytest.mark.asyncio
async def test_bot_profile_widget_user_methods(client):
    client.responses = [T.messages.BotWidgetQueryAnswer(result="hi"),
                        T.messages.WidgetPublicData(hash=1, data="pub", period=10)]

    assert await client.get_bot_profile_widget_query_answer(BOT_ID, "hello") == "hi"
    public = await client.get_bot_profile_widget_public_data(BOT_ID)

    query, data = client.requests
    assert isinstance(query, raw.functions.bots.GetProfileWidgetQueryAnswer)
    assert query.bot == T.InputUser(user_id=BOT_ID, access_hash=7) and query.data == b"hello"
    assert isinstance(data, raw.functions.bots.GetProfileWidgetPublicData)
    assert public.data == "pub" and public.poll_period == 10


# ---------------------------------------------------------------------------------------------------------------
# Widget queries
# ---------------------------------------------------------------------------------------------------------------

def card():
    return T.wallet.Card(address="EQcard", balance=5)


def user_wallet():
    return T.UserWallet(address="EQwallet", balance=7, public_key=b"key", state_init=b"init")


@pytest.mark.asyncio
async def test_dispatcher_parses_widget_queries(client):
    dispatcher = Dispatcher(client)
    users = {USER_ID: raw_user(), BOT_ID: raw_user(BOT_ID, bot=True)}
    chats = {CHANNEL_RAW_ID: raw_channel()}

    async def parse(update):
        query, handler = await dispatcher.update_parsers[type(update)](update, users, chats)
        assert handler is pyrogram.handlers.WidgetQueryHandler
        assert isinstance(query, types.WidgetQuery)
        return query

    message = await parse(wire(T.UpdateBotWidgetQuery(
        query_id=1, query_type=T.WidgetQueryTypeData(with_wallet=True), user_id=USER_ID,
        peer=T.PeerChannel(channel_id=CHANNEL_RAW_ID), msg_id=10, chat_instance=555, chat_type="supergroup",
        data=b"refresh", widget_id=77, wallet_card=card()
    )))
    assert message.id == "1" and message.source == enums.WidgetQuerySource.MESSAGE
    assert message.type == enums.WidgetQueryType.DATA and message.with_wallet is True
    assert message.data == b"refresh" and message.from_user.id == USER_ID
    assert message.chat.id == CHANNEL_ID and message.message_id == 10
    assert message.chat_instance == "555" and message.chat_type == "supergroup" and message.widget_id == 77
    assert message.wallet_card.address == "EQcard" and message.wallet_card.balance == 5
    assert message.wallet_card.public_key is None and message.wallet is None

    inline_id = T.InputBotInlineMessageID(dc_id=2, id=3, access_hash=4)
    inline = await parse(wire(T.UpdateInlineBotWidgetQuery(
        query_id=2, user_id=USER_ID, inline_message_id=inline_id, chat_instance=6, chat_type="private",
        data=b"x", query_type=T.WidgetQueryTypeSignData(wallet=user_wallet(), sign_data=T.DataJSON(data='{"s":1}'))
    )))
    assert inline.source == enums.WidgetQuerySource.INLINE_MESSAGE
    assert inline.inline_message_id == utils.pack_inline_message_id(inline_id)
    assert inline.chat is None and inline.message_id is None and inline.widget_id is None
    assert inline.type == enums.WidgetQueryType.SIGN_DATA and inline.sign_data == '{"s":1}'
    assert inline.wallet.address == "EQwallet" and inline.wallet.public_key == b"key"
    assert inline.wallet.state_init == b"init" and inline.wallet_card is None

    copy = await parse(wire(T.UpdateBotWidgetCopyQuery(
        query_id=3, user_id=USER_ID, data=b"y", widget_id=77,
        query_type=T.WidgetQueryTypeSentTransaction(wallet=user_wallet(), msg_hash="abc")
    )))
    assert copy.source == enums.WidgetQuerySource.SHARED_WIDGET_COPY and copy.widget_id == 77
    assert copy.type == enums.WidgetQueryType.SENT_TRANSACTION and copy.msg_hash == "abc"
    assert copy.chat_instance is None and copy.chat_type is None

    profile = await parse(wire(T.UpdateBotProfileWidgetQuery(
        query_id=4, user_id=USER_ID, data=b"z", query_type=T.WidgetQueryTypeData()
    )))
    assert profile.source == enums.WidgetQuerySource.BOT_PROFILE
    assert profile.with_wallet is False and profile.chat is None


@pytest.mark.asyncio
async def test_widget_query_from_unknown_chat_and_unknown_type(client):
    query = types.WidgetQuery._parse(client, wire(T.UpdateBotWidgetQuery(
        query_id=5, query_type=T.WidgetQueryTypeData(), user_id=USER_ID,
        peer=T.PeerChannel(channel_id=CHANNEL_RAW_ID), msg_id=10, chat_instance=1, chat_type="channel", data=b""
    )), {USER_ID: raw_user()}, {})

    assert query.chat.id == CHANNEL_ID and query.chat.type == enums.ChatType.SUPERGROUP

    future = wire(T.UpdateBotProfileWidgetQuery(query_id=6, user_id=USER_ID, data=b"", query_type=T.WidgetQueryTypeData()))
    future.query_type = object()  # a query type from a newer layer
    assert types.WidgetQuery._parse(client, future, {USER_ID: raw_user()}, {}).type == enums.WidgetQueryType.UNKNOWN


@pytest.mark.asyncio
async def test_widget_query_answer_bound_method(client):
    query = types.WidgetQuery._parse(client, wire(T.UpdateBotProfileWidgetQuery(
        query_id=8, user_id=USER_ID, data=b"", query_type=T.WidgetQueryTypeData()
    )), {USER_ID: raw_user()}, {})

    assert await query.answer("done") is True
    assert client.requests[0] == raw.functions.messages.SetBotWidgetQueryAnswer(query_id=8, result="done")


def test_on_widget_query_decorator_for_plugins():
    @pyrogram.Client.on_widget_query(group=3)
    async def on_query(_, __):
        pass

    (handler, group), = on_query.handlers
    assert isinstance(handler, pyrogram.handlers.WidgetQueryHandler) and handler.callback is on_query
    assert group == 3


# ---------------------------------------------------------------------------------------------------------------
# Inline results
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_input_widget_message_content(client):
    markup = types.InlineKeyboardMarkup([[types.InlineKeyboardButton("Open", callback_data="open")]])

    new = await types.InputWidgetMessageContent(
        HTML, width=200, public_data="pub", caption="__hi__", allow_queries=True, is_shared=True,
        show_caption_above_media=True
    ).write(client, markup)
    shared = await types.InputWidgetMessageContent(widget_id=77, chat_data="here").write(client, None)

    assert isinstance(wire(new), T.InputBotInlineMessageWidget)
    assert new.html == HTML and new.width == 200 and new.height == 0 and new.public_data == "pub"
    assert new.allow_queries is True and new.shared_widget is True and new.invert_media is True
    assert new.message == "hi" and new.entities[0] == T.MessageEntityItalic(offset=0, length=2)
    assert isinstance(new.reply_markup, T.ReplyInlineMarkup)

    shared = wire(shared)
    assert isinstance(shared, T.InputBotInlineMessageWidgetId)
    assert shared.widget_id == 77 and shared.chat_data == "here" and shared.message == "" and not shared.invert_media

    with pytest.raises(ValueError):
        types.InputWidgetMessageContent()
