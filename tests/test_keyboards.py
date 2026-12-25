#  Hawkgram - Telegram MTProto API Client Library for Python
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

"""Offline tests for reply and inline keyboards: every raw button type of the current layer has a high-level form."""

import re
from pathlib import Path

import pytest

from pyrogram import enums, raw, types
from .test_layer_229 import BOT_ID, FakeClient, USER_ID, wire

T = raw.types
SCHEMA = Path(__file__).parent.parent / "compiler" / "api" / "source" / "main_api.tl"

RIGHTS = types.ChatPrivileges(can_edit_stories=True, can_manage_topics=True, can_manage_direct_messages=True)
RAW_RIGHTS = T.ChatAdminRights(other=True, edit_stories=True, manage_topics=True, manage_direct_messages=True)


@pytest.fixture
def client():
    return FakeClient()


def same(a, b):
    """Raw ``==`` ignores the types, so compare what is sent."""
    return a.write() == b.write()


def constructors(base):
    """Names of all raw constructors of a TL type in the schema."""
    names = re.findall(rf"^(\w+)#.* = {base};$", SCHEMA.read_text(encoding="utf-8"), re.MULTILINE)
    assert names
    return {name[0].upper() + name[1:] for name in names}


def requested_peer(peer_type, button_id=7, max_quantity=1, requested=True):
    return T.InputButtonTypeRequestPeer(
        button_id=button_id, peer_type=peer_type, max_quantity=max_quantity,
        name_requested=requested, username_requested=requested, photo_requested=requested
    )


# High-level arguments of a KeyboardButton -> the raw button type they are sent as
REPLY_BUTTONS = [
    ({}, T.ButtonTypeDefault()),
    ({"request_contact": True}, T.ButtonTypeRequestPhone()),
    ({"request_location": True}, T.ButtonTypeRequestGeoLocation()),
    ({"request_poll": types.KeyboardButtonPollType()}, T.ButtonTypeRequestPoll()),
    ({"request_poll": types.KeyboardButtonPollType(enums.PollType.QUIZ)}, T.ButtonTypeRequestPoll(quiz=True)),
    ({"request_poll": types.KeyboardButtonPollType(enums.PollType.REGULAR)}, T.ButtonTypeRequestPoll(quiz=False)),
    ({"web_app": types.WebAppInfo(url="https://a.b")}, T.ButtonTypeSimpleWebView(url="https://a.b")),
    ({"request_user": types.RequestPeerTypeUser(button_id=7, is_bot=False, max=3)},
     requested_peer(T.RequestPeerTypeUser(bot=False), max_quantity=3)),
    ({"request_chat": types.RequestPeerTypeChat(button_id=7, is_forum=True, user_privileges=RIGHTS,
                                                bot_privileges=RIGHTS)},
     requested_peer(T.RequestPeerTypeChat(forum=True, user_admin_rights=RAW_RIGHTS, bot_admin_rights=RAW_RIGHTS))),
    ({"request_chat": types.RequestPeerTypeChannel(button_id=7, is_creator=True, user_privileges=RIGHTS,
                                                   bot_privileges=RIGHTS)},
     requested_peer(T.RequestPeerTypeBroadcast(creator=True, user_admin_rights=RAW_RIGHTS,
                                               bot_admin_rights=RAW_RIGHTS))),
    ({"request_managed_bot": types.RequestPeerTypeManagedBot(button_id=7, suggested_name="Helper",
                                                             suggested_username="helper_bot")},
     requested_peer(T.RequestPeerTypeCreateBot(bot_managed=True, suggested_name="Helper",
                                               suggested_username="helper_bot"), requested=None)),
]

# The same for an InlineKeyboardButton. The last item is the type Telegram sends back, if it's another one
INLINE_BUTTONS = [
    ({"callback_data": "x"}, T.InlineButtonTypeCallback(data=b"x"), None),
    ({"callback_data": b"\xff", "requires_password": True},
     T.InlineButtonTypeCallback(data=b"\xff", requires_password=True), None),
    ({"url": "https://a.b"}, T.InlineButtonTypeUrl(url="https://a.b"), None),
    ({"web_app": types.WebAppInfo(url="https://a.b")}, T.InlineButtonTypeWebView(url="https://a.b"), None),
    ({"login_url": types.LoginUrl(url="https://a.b")},
     T.InputInlineButtonTypeUrlAuth(url="https://a.b", bot=T.InputPeerSelf()),
     T.InlineButtonTypeUrlAuth(url="https://a.b", button_id=3)),
    ({"user_id": USER_ID}, T.InputInlineButtonTypeUserProfile(user_id=T.InputPeerUser(user_id=USER_ID, access_hash=7)),
     T.InlineButtonTypeUserProfile(user_id=USER_ID)),
    ({"switch_inline_query": "q"}, T.InlineButtonTypeSwitchInline(query="q"), None),
    ({"switch_inline_query_current_chat": "q"}, T.InlineButtonTypeSwitchInline(query="q", same_peer=True), None),
    ({"switch_inline_query_chosen_chat": types.SwitchInlineQueryChosenChat("q", allow_same_bot_chat=True)},
     T.InlineButtonTypeSwitchInline(query="q", peer_types=[T.InlineQueryPeerTypeSameBotPM()]), None),
    ({"callback_game": types.CallbackGame()}, T.InlineButtonTypeGame(), None),
    ({"copy_text": "c"}, T.InlineButtonTypeCopy(copy_text="c"), None),
    ({"disabled": True}, T.InlineButtonTypeDisabled(), None),
]

STYLES = [
    ({}, None),
    ({"style": enums.ButtonStyle.PRIMARY}, T.KeyboardButtonStyle(bg_primary=True)),
    ({"style": enums.ButtonStyle.SUCCESS, "icon_custom_emoji_id": "55"},
     T.KeyboardButtonStyle(bg_success=True, icon=55)),
    ({"style": enums.ButtonStyle.DANGER}, T.KeyboardButtonStyle(bg_danger=True)),
    ({"icon_custom_emoji_id": "55"}, T.KeyboardButtonStyle(icon=55)),
]


def test_every_raw_type_is_covered():
    """Fails when a new layer adds a button type: give it a high-level form and a case above."""
    reply = {type(button_type).__name__ for _, button_type in REPLY_BUTTONS}
    # What Telegram sends back for InputButtonTypeRequestPeer: test_received_request_buttons
    assert reply | {"ButtonTypeRequestPeer"} == constructors("ButtonType")

    inline = {type(x).__name__ for _, *button_types in INLINE_BUTTONS for x in button_types if x}
    # InlineKeyboardButtonBuy: test_buy_button
    assert inline | {"InlineButtonTypeBuy"} == constructors("InlineButtonType")

    peer_types = {type(x.peer_type).__name__ for _, x in REPLY_BUTTONS if hasattr(x, "peer_type")}
    assert peer_types == constructors("RequestPeerType")

    chosen = types.SwitchInlineQueryChosenChat("", True, True, True, True, True).write()
    assert {type(x).__name__ for x in chosen.peer_types} == constructors("InlineQueryPeerType")

    assert constructors("ReplyMarkup") == {
        "ReplyKeyboardHide", "ReplyKeyboardForceReply", "ReplyKeyboardMarkup", "ReplyInlineMarkup"
    }


@pytest.mark.parametrize("kwargs, expected", REPLY_BUTTONS)
@pytest.mark.parametrize("style, raw_style", STYLES)
def test_reply_buttons(kwargs, expected, style, raw_style):
    sent = types.KeyboardButton("x", **kwargs, **style).write()
    assert same(sent, T.KeyboardButton(text="x", type=expected, style=raw_style))

    read = types.KeyboardButton.read(wire(sent))
    if not kwargs and not style:
        assert read == "x" and isinstance(read, str)
    else:
        assert same(read.write(), sent)


@pytest.mark.parametrize("kwargs, expected", [x for x in REPLY_BUTTONS if hasattr(x[1], "peer_type")])
def test_received_request_buttons(kwargs, expected):
    received = wire(T.KeyboardButton(text="x", type=T.ButtonTypeRequestPeer(
        button_id=7, peer_type=expected.peer_type, max_quantity=expected.max_quantity)))
    name, = kwargs
    request = getattr(types.KeyboardButton.read(received), name)

    assert isinstance(request, type(kwargs[name]))
    assert request.button_id == 7
    if name == "request_chat":
        assert isinstance(request.user_privileges, types.ChatPrivileges)
        assert request.user_privileges.can_edit_stories and not request.user_privileges.can_post_stories
    assert same(types.KeyboardButton.read(received).write(), T.KeyboardButton(text="x", type=expected))


@pytest.mark.parametrize("kwargs, expected, answer", INLINE_BUTTONS)
@pytest.mark.parametrize("style, raw_style", STYLES)
@pytest.mark.asyncio
async def test_inline_buttons(client, kwargs, expected, answer, style, raw_style):
    sent = await types.InlineKeyboardButton("x", **kwargs, **style).write(client)
    assert same(sent, T.KeyboardInlineButton(text="x", type=expected, style=raw_style))

    received = wire(T.KeyboardInlineButton(text="x", type=answer or expected, style=raw_style))
    read = types.InlineKeyboardButton.read(received)
    assert read.style == style.get("style", enums.ButtonStyle.DEFAULT)
    assert read.icon_custom_emoji_id == style.get("icon_custom_emoji_id")
    assert same(await read.write(client), sent)


@pytest.mark.parametrize("style, raw_style", STYLES)
@pytest.mark.asyncio
async def test_buy_button(client, style, raw_style):
    sent = await types.InlineKeyboardButtonBuy("Pay", **style).write(client)
    assert same(sent, T.KeyboardInlineButton(text="Pay", type=T.InlineButtonTypeBuy(), style=raw_style))

    read = types.InlineKeyboardButton.read(wire(sent))
    assert isinstance(read, types.InlineKeyboardButtonBuy)
    assert same(await read.write(client), sent)


class NewButtonType:
    """A button type of a newer layer."""


@pytest.mark.asyncio
async def test_unknown_buttons_keep_their_text(client):
    inline = types.InlineKeyboardMarkup.read(T.ReplyInlineMarkup(rows=[T.KeyboardInlineButtonRow(
        buttons=[T.KeyboardInlineButton(text="new", type=NewButtonType())])]))
    assert inline.inline_keyboard[0][0].text == "new"
    assert same(wire(await inline.write(client)).rows[0].buttons[0].type, T.InlineButtonTypeDisabled())

    reply = types.ReplyKeyboardMarkup.read(T.ReplyKeyboardMarkup(rows=[T.KeyboardButtonRow(buttons=[
        T.KeyboardButton(text="new", type=NewButtonType()),
        T.KeyboardButton(text="peer", type=T.ButtonTypeRequestPeer(button_id=1, peer_type=NewButtonType(),
                                                                   max_quantity=1))
    ])]))
    assert reply.keyboard == [["new", "peer"]]
    assert same(wire(await reply.write(client)).rows[0].buttons[0].type, T.ButtonTypeDefault())


@pytest.mark.asyncio
async def test_inline_button_without_an_action_is_refused(client):
    with pytest.raises(ValueError, match="Forgotten"):
        await types.InlineKeyboardButton("Forgotten").write(client)


@pytest.mark.parametrize("force_reply", [None, True])
@pytest.mark.asyncio
async def test_markups_can_force_a_reply(client, force_reply):
    for markup in (
        types.ReplyKeyboardMarkup([["a"]], force_reply=force_reply),
        types.InlineKeyboardMarkup([[types.InlineKeyboardButton("a", url="https://a.b")]], force_reply=force_reply)
    ):
        sent = wire(await markup.write(client))
        assert bool(sent.force_reply) is bool(force_reply)
        assert same(await type(markup).read(sent).write(client), sent)


@pytest.mark.asyncio
async def test_prepared_keyboard_buttons(client):
    button = types.KeyboardButton("Choose", request_user=types.RequestPeerTypeUser(button_id=7))
    client.responses = [T.bots.RequestedButton(webapp_req_id="abc")]
    assert await client.save_prepared_keyboard_button(USER_ID, button) == "abc"
    request = client.requests.pop()
    assert isinstance(request, raw.functions.bots.RequestWebViewButton)
    assert same(request.user_id, T.InputUser(user_id=USER_ID, access_hash=7))
    assert same(request.button, button.write())

    client.responses = [button.write()]
    received = await client.get_prepared_keyboard_button("some_bot", "abc")
    request = client.requests.pop()
    assert isinstance(request, raw.functions.bots.GetRequestedWebViewButton)
    assert same(request.bot, T.InputUser(user_id=BOT_ID, access_hash=8)) and request.webapp_req_id == "abc"
    assert received.request_user.button_id == 7

    client.responses = [T.KeyboardButton(text="plain", type=T.ButtonTypeDefault())]
    received = await client.get_prepared_keyboard_button("some_bot", "abc")
    assert isinstance(received, types.KeyboardButton) and received.text == "plain"


@pytest.mark.asyncio
async def test_click_on_reply_keyboards(client, monkeypatch):
    sent = []

    async def reply(self, text, quote=None):
        sent.append(text)

    monkeypatch.setattr(types.Message, "reply", reply)
    message = types.Message(id=1, client=client, reply_markup=types.ReplyKeyboardMarkup([
        ["plain", types.KeyboardButton("styled", style=enums.ButtonStyle.DANGER)],
        [types.KeyboardButton("contact", request_contact=True)]
    ]))

    await message.click(0)
    await message.click(1)
    await message.click("plain")
    await message.click("styled")
    assert sent == ["plain", "styled", "plain", "styled"]
    # Pressing it would share something, which sending the text doesn't do
    with pytest.raises(ValueError):
        await message.click("contact")
