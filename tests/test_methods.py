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

"""Regression tests for Client methods, with requests and answers going through FakeClient"""

import asyncio
import time
from datetime import datetime
from io import BytesIO
from types import SimpleNamespace

import pytest
import pytest_asyncio

import pyrogram
from pyrogram import errors, raw, types, utils
from pyrogram.file_id import FileId, FileType, ThumbnailSource
from pyrogram.raw.core.primitives import Long
from pyrogram.session.internals import MsgId
from .test_layer_229 import FakeClient, USER_ID, BOT_ID, CHANNEL_ID, CHANNEL_RAW_ID, raw_user, updates

T = raw.types

GROUP_RAW_ID = 77
OTHER_USER_ID = 3


@pytest.fixture
def client():
    return FakeClient()


def message(message_id, peer):
    return T.Message(id=message_id, peer_id=peer, date=1, message="text")


def found(*messages):
    return T.messages.Messages(messages=list(messages), topics=[], chats=[], users=[])


# ---------------------------------------------------------------------------------------------------------------
# delete_messages only deletes messages of the given chat
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("chat_id, own_peer", [
    (USER_ID, T.PeerUser(user_id=USER_ID)),
    (-GROUP_RAW_ID, T.PeerChat(chat_id=GROUP_RAW_ID)),
])
async def test_delete_messages_skips_messages_of_other_chats(client, chat_id, own_peer):
    # Private chats and basic groups share message ids: id 6 is in another chat, id 7 doesn't exist
    client.responses = [
        found(
            message(5, own_peer),
            message(6, T.PeerChat(chat_id=GROUP_RAW_ID + 1)),
            T.MessageEmpty(id=7),
            message(8, own_peer),
        ),
        T.messages.AffectedMessages(pts=10, pts_count=2),
    ]

    assert await client.delete_messages(chat_id, [5, 6, 7, 8], revoke=False) == 2

    get_messages, delete = client.requests
    assert get_messages.id == [T.InputMessageID(id=i) for i in (5, 6, 7, 8)]
    assert isinstance(delete, raw.functions.messages.DeleteMessages)
    assert delete.id == [5, 8]
    assert not delete.revoke


@pytest.mark.asyncio
async def test_delete_messages_deletes_nothing_when_no_message_is_in_the_chat(client):
    # A bot asked to delete message 6 "in chat USER_ID" must not delete it from another chat
    client.responses = [found(message(6, T.PeerUser(user_id=OTHER_USER_ID)))]

    assert await client.delete_messages(USER_ID, 6) == 0
    assert len(client.requests) == 1


@pytest.mark.asyncio
async def test_delete_messages_in_saved_messages(client):
    await client.storage.open()
    await client.storage.user_id(USER_ID)

    client.responses = [
        found(message(5, T.PeerUser(user_id=USER_ID)), message(6, T.PeerUser(user_id=OTHER_USER_ID))),
        T.messages.AffectedMessages(pts=10, pts_count=1),
    ]

    assert await client.delete_messages("me", [5, 6]) == 1
    assert client.requests[1].id == [5]


@pytest.mark.asyncio
async def test_delete_messages_in_channels_names_the_channel(client):
    client.responses = [T.messages.AffectedMessages(pts=10, pts_count=2)]

    assert await client.delete_messages(CHANNEL_ID, [5, 6]) == 2

    (delete,) = client.requests
    assert isinstance(delete, raw.functions.channels.DeleteMessages)
    assert delete.channel == T.InputPeerChannel(channel_id=CHANNEL_RAW_ID, access_hash=9)
    assert delete.id == [5, 6]


# ---------------------------------------------------------------------------------------------------------------
# send_payment_form only pays what the caller allows, and doesn't fail after the stars are spent
# ---------------------------------------------------------------------------------------------------------------

def raw_photo():
    return T.Photo(id=1, access_hash=2, file_reference=b"", date=1, dc_id=2,
                   sizes=[T.PhotoSize(type="x", w=10, h=10, size=100)])


def raw_document(*attributes):
    return T.Document(id=3, access_hash=4, file_reference=b"", date=1, mime_type="video/mp4", size=1000, dc_id=2,
                      attributes=list(attributes))


def extended_media(*medias, msg_id=1):
    return T.UpdateMessageExtendedMedia(peer=T.PeerUser(user_id=USER_ID), msg_id=msg_id, extended_media=list(medias))


def bought(media):
    return T.MessageExtendedMedia(media=media)


def stars_payment_form(star_count, currency="XTR"):
    return T.payments.PaymentFormStars(
        form_id=42, bot_id=USER_ID, title="Title", description="Description", users=[],
        invoice=T.Invoice(currency=currency, prices=[T.LabeledPrice(label="Media", amount=star_count)])
    )


async def pay(client, result):
    client.responses = [stars_payment_form(100), result]

    medias = await client.send_payment_form(invoice_link="https://t.me/$slug", max_star_count=100)

    # The form was paid exactly once
    get_form, request = client.requests
    assert isinstance(get_form.invoice, T.InputInvoiceSlug) and get_form.invoice.slug == "slug"
    assert isinstance(request, raw.functions.payments.SendStarsForm) and request.form_id == 42

    return medias


@pytest.mark.asyncio
async def test_send_payment_form_returns_every_bought_media(client):
    video = raw_document(T.DocumentAttributeVideo(duration=1, w=10, h=10), T.DocumentAttributeFilename(file_name="v.mp4"))
    result = T.payments.PaymentResult(updates=updates(
        T.UpdateConfig(),
        extended_media(bought(T.MessageMediaPhoto(photo=raw_photo())), msg_id=1),
        extended_media(bought(T.MessageMediaDocument(document=video)), msg_id=2),
    ))

    medias = await pay(client, result)

    # Only the first update with media used to be read
    assert [type(m) for m in medias] == [types.Photo, types.Video]
    assert medias[1].file_name == "v.mp4"


@pytest.mark.asyncio
@pytest.mark.parametrize("result", [
    # An invoice that isn't for paid media (used to return None)
    T.payments.PaymentResult(updates=updates(T.UpdateConfig())),
    # A single update (used to raise AttributeError)
    T.payments.PaymentResult(updates=T.UpdateShort(update=T.UpdateConfig(), date=1)),
    # Media still shown as a preview (used to raise AttributeError)
    T.payments.PaymentResult(updates=updates(extended_media(T.MessageExtendedMediaPreview(w=10, h=10)))),
    # A document that isn't a video (used to raise KeyError)
    T.payments.PaymentResult(updates=updates(extended_media(bought(T.MessageMediaDocument(
        document=raw_document(T.DocumentAttributeFilename(file_name="a.zip"))
    ))))),
], ids=["no-media", "update-short", "preview", "not-a-video"])
async def test_send_payment_form_does_not_fail_after_paying(client, result):
    medias = await pay(client, result)

    assert isinstance(medias, types.List) and list(medias) == []


@pytest.mark.asyncio
async def test_send_payment_form_pays_nothing_without_max_star_count(client):
    # Whatever the invoice cost used to be paid, e.g. for an invoice link a user had sent to a bot
    client.responses = [stars_payment_form(100)]

    with pytest.raises(ValueError, match="costs 100 Telegram Stars"):
        await client.send_payment_form(invoice_link="https://t.me/$slug")

    assert [type(r) for r in client.requests] == [raw.functions.payments.GetPaymentForm]


@pytest.mark.asyncio
@pytest.mark.parametrize("form", [stars_payment_form(101), stars_payment_form(100, currency="USD")],
                         ids=["too-much", "not-stars"])
async def test_send_payment_form_refuses_other_prices(client, form):
    client.responses = [form]

    with pytest.raises(ValueError, match="nothing was paid"):
        await client.send_payment_form(chat_id=USER_ID, message_id=7, max_star_count=100)

    (get_form,) = client.requests
    assert isinstance(get_form.invoice, T.InputInvoiceMessage) and get_form.invoice.msg_id == 7


# ---------------------------------------------------------------------------------------------------------------
# transfer_gift and upgrade_gift only pay what the caller allows
# ---------------------------------------------------------------------------------------------------------------

def gift_payment_form(star_count, currency="XTR"):
    return T.payments.PaymentFormStarGift(
        form_id=42,
        invoice=T.Invoice(currency=currency, prices=[T.LabeledPrice(label="Gift", amount=star_count)])
    )


async def transfer(client, **kwargs):
    return await client.transfer_gift(message_id=5, to_chat_id=USER_ID, **kwargs)


async def upgrade(client, **kwargs):
    return await client.upgrade_gift(message_id=5, **kwargs)


gift_actions = pytest.mark.parametrize("action, free_request, invoice_type", [
    (transfer, raw.functions.payments.TransferStarGift, T.InputInvoiceStarGiftTransfer),
    (upgrade, raw.functions.payments.UpgradeStarGift, T.InputInvoiceStarGiftUpgrade),
], ids=["transfer", "upgrade"])


@pytest.mark.asyncio
@gift_actions
async def test_free_gift_action_pays_nothing(client, action, free_request, invoice_type):
    client.responses = [updates()]

    assert await action(client) is True
    assert [type(r) for r in client.requests] == [free_request]


@pytest.mark.asyncio
@gift_actions
async def test_paid_gift_action_pays_nothing_by_default(client, action, free_request, invoice_type):
    # The stars used to be paid automatically, whatever the price
    client.responses = [errors.PaymentRequired()]

    with pytest.raises(errors.PaymentRequired):
        await action(client)

    assert [type(r) for r in client.requests] == [free_request]


@pytest.mark.asyncio
@gift_actions
async def test_paid_gift_action_pays_within_max_star_count(client, action, free_request, invoice_type):
    client.responses = [errors.PaymentRequired(), gift_payment_form(25), T.payments.PaymentResult(updates=updates())]

    assert await action(client, max_star_count=25) is True

    _, get_form, pay = client.requests
    assert isinstance(get_form, raw.functions.payments.GetPaymentForm)
    assert isinstance(get_form.invoice, invoice_type)
    assert isinstance(pay, raw.functions.payments.SendStarsForm)
    assert pay.form_id == 42 and pay.invoice == get_form.invoice


@pytest.mark.asyncio
@gift_actions
@pytest.mark.parametrize("form", [gift_payment_form(26), gift_payment_form(25, currency="USD")], ids=["too-much", "not-stars"])
async def test_paid_gift_action_refuses_other_prices(client, action, free_request, invoice_type, form):
    client.responses = [errors.PaymentRequired(), form]

    with pytest.raises(ValueError, match="nothing was paid"):
        await action(client, max_star_count=25)

    assert not any(isinstance(r, raw.functions.payments.SendStarsForm) for r in client.requests)


@pytest.mark.asyncio
async def test_gift_shortcuts_pass_max_star_count(client):
    gift = types.Gift(client=client, id=1, message_id=5)

    for call in (gift.transfer(USER_ID), gift.upgrade()):
        client.responses = [errors.PaymentRequired()]

        with pytest.raises(errors.PaymentRequired):
            await call

    client.requests.clear()
    client.responses = [errors.PaymentRequired(), gift_payment_form(10), T.payments.PaymentResult(updates=updates())]

    assert await gift.transfer(USER_ID, max_star_count=10) is True
    assert isinstance(client.requests[-1], raw.functions.payments.SendStarsForm)


# ---------------------------------------------------------------------------------------------------------------
# send_gift only pays the price the caller agreed to
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_send_gift_pays_nothing_without_max_star_count(client):
    # The gift's price used to be paid whatever it was, e.g. for a gift_id that came from user input
    client.responses = [gift_payment_form(999999)]

    with pytest.raises(ValueError, match="costs 999999 Telegram Stars"):
        await client.send_gift(chat_id=USER_ID, gift_id=1)

    assert [type(r) for r in client.requests] == [raw.functions.payments.GetPaymentForm]


@pytest.mark.asyncio
@pytest.mark.parametrize("form", [gift_payment_form(51), gift_payment_form(50, currency="USD")],
                         ids=["too-much", "not-stars"])
async def test_send_gift_refuses_other_prices(client, form):
    client.responses = [form]

    with pytest.raises(ValueError, match="nothing was paid"):
        await client.send_gift(chat_id=USER_ID, gift_id=1, max_star_count=50)

    assert not any(isinstance(r, raw.functions.payments.SendStarsForm) for r in client.requests)


@pytest.mark.asyncio
async def test_send_gift_pays_within_max_star_count(client):
    client.responses = [gift_payment_form(50), T.payments.PaymentResult(updates=updates())]

    assert await client.send_gift(chat_id=USER_ID, gift_id=1, text="Hi", pay_for_upgrade=True, max_star_count=50) is True

    get_form, pay = client.requests
    assert isinstance(get_form.invoice, T.InputInvoiceStarGift)
    assert get_form.invoice.gift_id == 1 and get_form.invoice.include_upgrade
    assert get_form.invoice.message.text == "Hi"
    assert isinstance(pay, raw.functions.payments.SendStarsForm)
    assert pay.form_id == 42 and pay.invoice == get_form.invoice


# ---------------------------------------------------------------------------------------------------------------
# Short message updates followed by a difference without messages
# ---------------------------------------------------------------------------------------------------------------

def short_message():
    return T.UpdateShortMessage(id=5, user_id=USER_ID, message="hi", pts=11, pts_count=1, date=1)


@pytest.mark.asyncio
@pytest.mark.parametrize("difference", [
    T.updates.DifferenceEmpty(date=1, seq=0),
    T.updates.DifferenceTooLong(pts=20),
], ids=["empty", "too-long"])
async def test_short_message_with_an_empty_difference_is_ignored(client, difference):
    await client.storage.open()
    client.responses = [difference]

    # This used to raise AttributeError (no new_messages), losing the update handling task
    await client.handle_updates(short_message())

    assert isinstance(client.requests[0], raw.functions.updates.GetDifference)
    assert client.dispatcher.updates_queue.empty()


@pytest.mark.asyncio
async def test_short_message_is_dispatched_from_the_difference(client):
    await client.storage.open()
    client.responses = [T.updates.Difference(
        new_messages=[message(5, T.PeerUser(user_id=USER_ID))], new_encrypted_messages=[], other_updates=[],
        chats=[], users=[], state=T.updates.State(pts=11, qts=0, date=1, seq=0, unread_count=0)
    )]

    await client.handle_updates(short_message())

    update, users, chats = client.dispatcher.updates_queue.get_nowait()
    assert isinstance(update, T.UpdateNewMessage) and update.message.id == 5


# ---------------------------------------------------------------------------------------------------------------
# leave_chat drops the channel's update state, by its id, once it has been left
# ---------------------------------------------------------------------------------------------------------------

async def client_with_channel_state(client):
    await client.storage.open()
    await client.storage.update_state((CHANNEL_ID, 5, None, 1, None))
    await client.storage.update_state((0, 9, None, 1, None))

    async def resolve_peer(peer_id):
        return T.InputPeerChannel(channel_id=CHANNEL_RAW_ID, access_hash=9)

    client.resolve_peer = resolve_peer

    return client


async def state_ids(client):
    return sorted(state[0] for state in await client.storage.update_state())


@pytest.mark.asyncio
@pytest.mark.parametrize("chat_id", [CHANNEL_ID, "@channel", "https://t.me/channel"])
async def test_leave_chat_removes_the_channel_state(client, chat_id):
    # The state was looked up by chat_id as given, and only with skip_updates=False (the default is True)
    client = await client_with_channel_state(client)
    client.responses = [updates()]

    await client.leave_chat(chat_id)

    assert isinstance(client.requests[0], raw.functions.channels.LeaveChannel)
    assert await state_ids(client) == [0]


@pytest.mark.asyncio
async def test_leave_chat_keeps_the_state_when_leaving_fails(client):
    client = await client_with_channel_state(client)
    client.skip_updates = False
    client.responses = [errors.ChannelPrivate()]

    with pytest.raises(errors.ChannelPrivate):
        await client.leave_chat(CHANNEL_ID)

    assert await state_ids(client) == [CHANNEL_ID, 0]


# ---------------------------------------------------------------------------------------------------------------
# delete_chat_history in channels
# ---------------------------------------------------------------------------------------------------------------

def deleted_in_channel(*message_ids):
    return T.UpdateDeleteChannelMessages(channel_id=CHANNEL_RAW_ID, messages=list(message_ids), pts=1, pts_count=1)


@pytest.mark.asyncio
@pytest.mark.parametrize("response, expected", [
    (updates(), 0),  # used to raise IndexError, after the history had been deleted
    (updates(T.UpdateConfig(), deleted_in_channel(1, 2), deleted_in_channel(3)), 3),
], ids=["no-updates", "several-updates"])
async def test_delete_chat_history_in_channels_counts_deleted_messages(client, response, expected):
    client.responses = [response]

    assert await client.delete_chat_history(CHANNEL_ID, revoke=True) == expected
    assert isinstance(client.requests[0], raw.functions.channels.DeleteHistory)


@pytest.mark.asyncio
@pytest.mark.parametrize("kwargs", [
    {"min_date": datetime(2026, 1, 1)},
    {"max_date": datetime(2026, 1, 1)},
    {"just_clear": True},
], ids=["min_date", "max_date", "just_clear"])
async def test_delete_chat_history_in_channels_refuses_unsupported_options(client, kwargs):
    # These were ignored for channels, so asking to delete a date range deleted the whole history
    with pytest.raises(ValueError):
        await client.delete_chat_history(CHANNEL_ID, revoke=True, **kwargs)

    assert client.requests == []


@pytest.mark.asyncio
async def test_delete_chat_history_by_date_in_private_chats(client):
    client.responses = [T.messages.AffectedHistory(pts=10, pts_count=4, offset=0)]

    assert await client.delete_chat_history(USER_ID, min_date=datetime(2026, 1, 1)) == 4
    assert client.requests[0].min_date == utils.datetime_to_timestamp(datetime(2026, 1, 1))


def affected(pts_count, offset):
    return T.messages.AffectedHistory(pts=1, pts_count=pts_count, offset=offset)


@pytest.mark.asyncio
async def test_delete_chat_history_deletes_a_long_history_completely(client):
    # Telegram deletes a long history in parts and asks for the request again while offset is positive. Only the
    # first part used to be deleted.
    client.responses = [affected(100, 250), affected(100, 50), affected(50, 0)]

    assert await client.delete_chat_history(USER_ID, revoke=True) == 250
    assert len(client.requests) == 3
    assert all(isinstance(r, raw.functions.messages.DeleteHistory) and r.revoke for r in client.requests)


@pytest.mark.asyncio
async def test_delete_chat_history_stops_when_the_offset_does_not_go_down(client):
    # A server that never finishes can't keep the client sending requests forever
    client.responses = [affected(10, 5), affected(0, 5)]

    assert await client.delete_chat_history(USER_ID) == 10
    assert len(client.requests) == 2


# ---------------------------------------------------------------------------------------------------------------
# send_resold_gift only pays the price the caller agreed to
# ---------------------------------------------------------------------------------------------------------------

GIFT_LINK = "https://t.me/nft/NekoHelmet-9215"


@pytest.mark.asyncio
async def test_resold_gift_is_not_bought_without_max_star_count(client):
    # The current resale price used to be paid, whatever the seller had just set it to
    client.responses = [gift_payment_form(500)]

    with pytest.raises(ValueError, match="costs 500 Telegram Stars"):
        await client.send_resold_gift(GIFT_LINK, USER_ID)

    (get_form,) = client.requests
    assert isinstance(get_form.invoice, T.InputInvoiceStarGiftResale) and get_form.invoice.slug == "NekoHelmet-9215"


@pytest.mark.asyncio
async def test_resold_gift_is_not_bought_above_max_star_count(client):
    client.responses = [gift_payment_form(501)]

    with pytest.raises(ValueError, match="nothing was paid"):
        await client.send_resold_gift(GIFT_LINK, USER_ID, max_star_count=500)

    assert not any(isinstance(r, raw.functions.payments.SendStarsForm) for r in client.requests)


@pytest.mark.asyncio
async def test_resold_gift_is_bought_within_max_star_count(client):
    client.responses = [gift_payment_form(500), T.payments.PaymentResult(updates=updates())]

    assert await client.send_resold_gift(GIFT_LINK, USER_ID, max_star_count=500) is None

    get_form, pay = client.requests
    assert isinstance(pay, raw.functions.payments.SendStarsForm)
    assert pay.form_id == 42 and pay.invoice == get_form.invoice


@pytest.mark.asyncio
async def test_resold_gift_returns_the_gift_message(client):
    # Parsing the payment result used to raise AttributeError, after the gift had been paid for
    gift_message = message(9, T.PeerUser(user_id=USER_ID))
    client.responses = [
        gift_payment_form(500),
        T.payments.PaymentResult(updates=updates(
            T.UpdateNewMessage(message=gift_message, pts=1, pts_count=1), users=[raw_user()]
        )),
    ]

    sent = await client.send_resold_gift(GIFT_LINK, USER_ID, max_star_count=500)

    assert isinstance(sent, types.Message) and sent.id == 9


# ---------------------------------------------------------------------------------------------------------------
# Business account methods act on behalf of the business connection
# ---------------------------------------------------------------------------------------------------------------

CONNECTION_ID = "connection"


@pytest.fixture
def business_client(client):
    async def get_business_connection(business_connection_id):
        assert business_connection_id == CONNECTION_ID
        return SimpleNamespace(id=CONNECTION_ID, user=SimpleNamespace(id=USER_ID))

    client.get_business_connection = get_business_connection

    return client


def on_behalf(request):
    """The query sent on behalf of the business account (they all raised TypeError before reaching Telegram)"""
    assert isinstance(request, raw.functions.InvokeWithBusinessConnection)
    assert request.connection_id == CONNECTION_ID

    return request.query


@pytest.mark.asyncio
async def test_get_business_account_star_balance(business_client):
    business_client.responses = [T.payments.StarsStatus(
        balance=T.StarsAmount(amount=7, nanos=0), chats=[], users=[]
    )]

    assert await business_client.get_business_account_star_balance(CONNECTION_ID) == 7

    (request,) = business_client.requests
    assert isinstance(on_behalf(request), raw.functions.payments.GetStarsStatus)


@pytest.mark.asyncio
async def test_get_business_account_gifts(business_client):
    business_client.responses = [T.payments.SavedStarGifts(count=0, gifts=[], chats=[], users=[])]

    assert [gift async for gift in business_client.get_business_account_gifts(CONNECTION_ID)] == []

    (request,) = business_client.requests
    assert isinstance(on_behalf(request), raw.functions.payments.GetSavedStarGifts)


@pytest.mark.asyncio
async def test_delete_business_messages(business_client):
    business_client.responses = [T.messages.AffectedMessages(pts=10, pts_count=2)]

    assert await business_client.delete_business_messages(CONNECTION_ID, [5, 6]) == 2

    (request,) = business_client.requests
    query = on_behalf(request)
    assert isinstance(query, raw.functions.messages.DeleteMessages) and query.id == [5, 6]


@pytest.mark.asyncio
async def test_transfer_business_account_stars(business_client):
    business_client.responses = [[raw_user(BOT_ID, bot=True)], stars_payment_form(50), T.payments.PaymentResult(
        updates=updates()
    )]

    assert await business_client.transfer_business_account_stars(CONNECTION_ID, 50) is True

    get_self, get_form, pay = business_client.requests
    assert get_self.id == [T.InputUserSelf()]
    get_form, pay = on_behalf(get_form), on_behalf(pay)
    assert isinstance(get_form.invoice, T.InputInvoiceBusinessBotTransferStars) and get_form.invoice.stars == 50
    assert isinstance(pay, raw.functions.payments.SendStarsForm)
    assert pay.form_id == 42 and pay.invoice == get_form.invoice


@pytest.mark.asyncio
@pytest.mark.parametrize("form", [stars_payment_form(51), stars_payment_form(50, currency="USD")],
                         ids=["too-much", "not-stars"])
async def test_transfer_business_account_stars_never_pays_more(business_client, form):
    business_client.responses = [[raw_user(BOT_ID, bot=True)], form]

    with pytest.raises(ValueError, match="nothing was paid"):
        await business_client.transfer_business_account_stars(CONNECTION_ID, 50)

    assert not any(
        isinstance(getattr(r, "query", r), raw.functions.payments.SendStarsForm) for r in business_client.requests
    )


# ---------------------------------------------------------------------------------------------------------------
# delete_stories raises errors, the updates watchdog survives them
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_delete_stories(client):
    assert await client.delete_stories([1, 2]) is True

    (request,) = client.requests
    assert isinstance(request, raw.functions.stories.DeleteStories)
    assert request.peer == T.InputPeerSelf() and request.id == [1, 2]


@pytest.mark.asyncio
async def test_delete_stories_raises_errors(client, capsys):
    # Every error used to be printed to stdout and returned as False, a flood wait too
    client.responses = [errors.FloodWait(value=5)]

    with pytest.raises(errors.FloodWait):
        await client.delete_stories(1)

    assert capsys.readouterr().out == ""


@pytest.mark.asyncio
async def test_updates_watchdog_keeps_running_after_an_error(client):
    client.UPDATES_WATCHDOG_INTERVAL = 0.01
    client.last_update_time = datetime(2000, 1, 1)
    client.responses = [OSError("connection lost")]
    task = asyncio.create_task(client.updates_watchdog())

    # The first GetState failing used to end the watchdog: no update would be asked for again
    for _ in range(100):
        if len(client.requests) >= 2:
            break

        await asyncio.sleep(0.01)

    client.updates_watchdog_event.set()
    await asyncio.wait_for(task, 1)

    assert len(client.requests) >= 2
    assert all(isinstance(r, raw.functions.updates.GetState) for r in client.requests)


# ---------------------------------------------------------------------------------------------------------------
# random_id: a caller's own message identifier, so a retried send never goes out twice
# ---------------------------------------------------------------------------------------------------------------

def sent_short(message_id=9):
    return T.UpdateShortSentMessage(id=message_id, pts=1, pts_count=1, date=1, out=True)


def document_message(message_id, peer):
    return T.Message(id=message_id, peer_id=peer, date=1, message="", media=T.MessageMediaDocument(
        document=T.Document(
            id=50, access_hash=5, file_reference=b"ref", date=1, mime_type="video/x-matroska", size=10, dc_id=2,
            attributes=[T.DocumentAttributeFilename(file_name="film.mkv")],
        )
    ))


def found_with_user(*messages):
    return T.messages.Messages(messages=list(messages), topics=[], chats=[], users=[raw_user()])


def new_message(raw_message):
    return updates(T.UpdateNewMessage(message=raw_message, pts=1, pts_count=1), users=[raw_user()])


@pytest.mark.asyncio
async def test_send_message_uses_the_callers_random_id(client):
    client.responses = [sent_short()]

    await client.send_message(USER_ID, "hi", random_id=123456789)

    assert client.requests[0].random_id == 123456789


@pytest.mark.asyncio
async def test_send_message_without_random_id_picks_a_new_one_each_time(client):
    client.responses = [sent_short(9), sent_short(10)]

    await client.send_message(USER_ID, "hi")
    await client.send_message(USER_ID, "hi")

    first, second = (r.random_id for r in client.requests)
    assert first and second and first != second


@pytest.mark.asyncio
async def test_two_processes_sending_in_the_same_second_pick_different_random_ids(client, monkeypatch):
    # A userbot sends ".ping" and the bot answers within the same second, from another process. random_ids were
    # msg_ids (the second, then a counter that restarts every second), so the first send of a second had the same
    # random_id in every process, and the bot's answer was refused with RANDOM_ID_DUPLICATE
    monkeypatch.setattr(time, "time", lambda: 1_765_000_000.25)
    client.responses = [sent_short(9), sent_short(10)]

    await client.send_message(USER_ID, ".ping")
    # The msg_id counter is process-wide: starting it again is how the other process stands
    monkeypatch.setattr(MsgId, "last_time", 0)
    monkeypatch.setattr(MsgId, "offset", 0)
    await client.send_message(USER_ID, "active")

    first, second = (r.random_id for r in client.requests)
    assert first != second


def test_rnd_id_is_a_signed_64_bit_number_that_is_not_derived_from_the_clock(monkeypatch):
    monkeypatch.setattr(time, "time", lambda: 1_765_000_000.25)

    ids = [utils.rnd_id() for _ in range(10_000)]

    assert len(set(ids)) == len(ids)
    assert all(-2 ** 63 <= i < 2 ** 63 for i in ids)
    # Not the clock's second in the upper 32 bits, as a msg_id would be
    assert sum(i >> 32 == 1_765_000_000 for i in ids) == 0
    # Valid on the wire as a TL long
    assert all(Long.read(BytesIO(Long(i))) == i for i in ids[:100])


@pytest.mark.asyncio
async def test_a_used_random_id_raises_random_id_duplicate(client):
    client.responses = [errors.RandomIdDuplicate()]

    with pytest.raises(errors.RandomIdDuplicate):
        await client.send_message(USER_ID, "hi", random_id=7)


@pytest.mark.asyncio
async def test_copy_message_of_a_file_uses_the_callers_random_id(client):
    peer = T.PeerUser(user_id=USER_ID)
    client.responses = [found_with_user(document_message(4, peer)), new_message(document_message(9, peer))]

    copied = await client.copy_message(USER_ID, USER_ID, 4, caption="film", random_id=-42)

    get, send = client.requests
    assert isinstance(send, raw.functions.messages.SendMedia)
    assert send.random_id == -42
    assert copied.id == 9


@pytest.mark.asyncio
async def test_copy_message_of_a_text_uses_the_callers_random_id(client):
    peer = T.PeerUser(user_id=USER_ID)
    client.responses = [found_with_user(message(4, peer)), sent_short()]

    await client.copy_message(USER_ID, USER_ID, 4, random_id=77)

    assert isinstance(client.requests[1], raw.functions.messages.SendMessage)
    assert client.requests[1].random_id == 77


@pytest.mark.asyncio
async def test_send_document_by_file_id_uses_the_callers_random_id(client):
    peer = T.PeerUser(user_id=USER_ID)
    client.responses = [found_with_user(document_message(4, peer)), new_message(document_message(9, peer))]
    file_id = (await client.get_messages(USER_ID, 4)).document.file_id

    await client.send_document(USER_ID, file_id, random_id=88)

    assert client.requests[-1].random_id == 88


@pytest.mark.asyncio
async def test_send_media_group_uses_one_random_id_per_item(client):
    peer = T.PeerUser(user_id=USER_ID)
    client.responses = [found_with_user(document_message(4, peer))]
    file_id = (await client.get_messages(USER_ID, 4)).document.file_id
    client.responses = [updates(
        T.UpdateNewMessage(message=document_message(9, peer), pts=1, pts_count=1),
        T.UpdateNewMessage(message=document_message(10, peer), pts=2, pts_count=1),
        users=[raw_user()],
    )]

    sent = await client.send_media_group(
        USER_ID, [types.InputMediaDocument(file_id), types.InputMediaDocument(file_id)], random_ids=[11, 12]
    )

    assert [m.random_id for m in client.requests[-1].multi_media] == [11, 12]
    assert [m.id for m in sent] == [9, 10]


@pytest.mark.asyncio
async def test_send_media_group_refuses_a_wrong_number_of_random_ids(client):
    with pytest.raises(ValueError, match="2 identifiers for 1 media"):
        await client.send_media_group(USER_ID, [types.InputMediaDocument("x")], random_ids=[1, 2])

    assert client.requests == []


@pytest.mark.asyncio
async def test_send_media_group_returns_the_messages_in_the_order_of_media(client):
    # An album sent again with the same random_ids comes back with its messages reversed
    peer = T.PeerUser(user_id=USER_ID)
    client.responses = [found_with_user(document_message(4, peer))]
    file_id = (await client.get_messages(USER_ID, 4)).document.file_id
    client.responses = [updates(
        T.UpdateMessageID(id=9, random_id=11),
        T.UpdateMessageID(id=10, random_id=12),
        T.UpdateNewMessage(message=document_message(10, peer), pts=2, pts_count=1),
        T.UpdateNewMessage(message=document_message(9, peer), pts=1, pts_count=1),
        users=[raw_user()],
    )]

    sent = await client.send_media_group(
        USER_ID, [types.InputMediaDocument(file_id), types.InputMediaDocument(file_id)], random_ids=[11, 12]
    )

    assert [m.id for m in sent] == [9, 10]


# ---------------------------------------------------------------------------------------------------------------
# delete_forum_topic raises Telegram's errors instead of printing them, and deletes big topics completely
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_delete_forum_topic_deletes_the_topic(client):
    client.responses = [T.messages.AffectedHistory(pts=2, pts_count=1, offset=0)]

    assert await client.delete_forum_topic(CHANNEL_ID, 5) is True

    request, = client.requests
    assert isinstance(request, raw.functions.messages.DeleteTopicHistory)
    assert request.peer == T.InputPeerChannel(channel_id=CHANNEL_RAW_ID, access_hash=9)
    assert request.top_msg_id == 5


@pytest.mark.asyncio
async def test_delete_forum_topic_deletes_a_big_topic_completely(client):
    # Like delete_chat_history: the request is sent again while Telegram answers with a positive offset
    client.responses = [affected(100, 120), affected(100, 20), affected(20, 0)]

    assert await client.delete_forum_topic(CHANNEL_ID, 5) is True
    assert len(client.requests) == 3
    assert all(r == client.requests[0] for r in client.requests)


@pytest.mark.asyncio
async def test_delete_forum_topic_stops_when_the_offset_does_not_go_down(client):
    client.responses = [affected(10, 5), affected(0, 7)]

    assert await client.delete_forum_topic(CHANNEL_ID, 5) is True
    assert len(client.requests) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [errors.TopicIdInvalid, errors.ChatAdminRequired])
async def test_delete_forum_topic_raises_errors(client, capsys, error):
    # Errors used to be printed to stdout and turned into False, so callers couldn't tell why it failed
    client.responses = [error()]

    with pytest.raises(error):
        await client.delete_forum_topic(CHANNEL_ID, 5)

    assert capsys.readouterr().out == ""


# ---------------------------------------------------------------------------------------------------------------
# Other requests Telegram does in parts are repeated until done too
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("call, before, request_type, expected", [
    (lambda c: c.leave_chat(-GROUP_RAW_ID, delete=True), [updates()], raw.functions.messages.DeleteHistory, None),
    (lambda c: c.delete_user_history(CHANNEL_ID, USER_ID), [], raw.functions.channels.DeleteParticipantHistory, True),
    (lambda c: c.unpin_all_chat_messages(CHANNEL_ID), [], raw.functions.messages.UnpinAllMessages, 3),
    (lambda c: c.read_poll_votes(CHANNEL_ID), [], raw.functions.messages.ReadPollVotes, True),
], ids=["leave_chat", "delete_user_history", "unpin_all_chat_messages", "read_poll_votes"])
async def test_requests_done_in_parts_are_repeated(client, call, before, request_type, expected):
    # Each of these used to send its request once, so only the first part was done
    client.responses = before + [affected(0, 7), affected(2, 4), affected(1, 0)]

    result = await call(client)

    parts = client.requests[len(before):]
    assert len(parts) == 3
    assert all(isinstance(r, request_type) and r == parts[0] for r in parts)

    if expected is None:  # leave_chat returns the answer to leaving
        assert isinstance(result, T.Updates)
    else:
        assert result == expected


# ---------------------------------------------------------------------------------------------------------------
# resolve_peer (the real method: the other tests replace it with a fake)
# ---------------------------------------------------------------------------------------------------------------

class PeerResolvingClient(FakeClient):
    """Uses the real resolve_peer, and caches the users and chats of answers like the real invoke does"""

    resolve_peer = pyrogram.Client.resolve_peer

    async def invoke(self, query, *args, **kwargs):
        r = await super().invoke(query, *args, **kwargs)
        await self.fetch_peers(getattr(r, "users", []))
        await self.fetch_peers(getattr(r, "chats", []))
        return r


@pytest_asyncio.fixture
async def resolving_client():
    client = PeerResolvingClient()
    await client.storage.open()
    client.is_connected = True

    await client.fetch_peers([
        T.User(id=USER_ID, access_hash=7, first_name="Alice", username="alice", phone="15550001"),
        T.Chat(id=55, title="Basic group", photo=T.ChatPhotoEmpty(), participants_count=2, date=1, version=1),
        T.Channel(id=CHANNEL_RAW_ID, access_hash=9, title="Channel", photo=T.ChatPhotoEmpty(), date=1),
    ])

    yield client

    await client.storage.close()


@pytest.mark.asyncio
async def test_resolve_peer_from_storage(resolving_client):
    client = resolving_client
    alice = T.InputPeerUser(user_id=USER_ID, access_hash=7)

    assert await client.resolve_peer(USER_ID) == alice
    assert await client.resolve_peer(-55) == T.InputPeerChat(chat_id=55)
    assert await client.resolve_peer(CHANNEL_ID) == T.InputPeerChannel(channel_id=CHANNEL_RAW_ID, access_hash=9)
    assert await client.resolve_peer("me") == T.InputPeerSelf()
    assert await client.resolve_peer("self") == T.InputPeerSelf()

    # Usernames, links and phone numbers are normalized before the lookup
    for peer in ("alice", "@Alice", " alice ", "https://t.me/alice", "+1 555 0001", "15550001"):
        assert await client.resolve_peer(peer) == alice, peer

    assert client.requests == []  # all of it came from the storage


@pytest.mark.asyncio
async def test_resolve_peer_asks_telegram_about_unknown_peers(resolving_client):
    client = resolving_client
    bob = T.User(id=4242, access_hash=42, first_name="Bob", username="bob")

    client.responses = [T.contacts.ResolvedPeer(peer=T.PeerUser(user_id=4242), chats=[], users=[bob])]
    assert await client.resolve_peer("@bob") == T.InputPeerUser(user_id=4242, access_hash=42)
    assert client.requests[-1] == raw.functions.contacts.ResolveUsername(username="bob")

    carol = T.User(id=4343, access_hash=43, first_name="Carol")
    client.responses = [[carol]]
    assert await client.resolve_peer(4343) == T.InputPeerUser(user_id=4343, access_hash=43)
    assert isinstance(client.requests[-1], raw.functions.users.GetUsers)

    other = T.Channel(id=777, access_hash=77, title="Other", photo=T.ChatPhotoEmpty(), date=1)
    client.responses = [T.messages.Chats(chats=[other])]
    assert await client.resolve_peer(utils.get_channel_id(777)) == T.InputPeerChannel(channel_id=777, access_hash=77)
    assert isinstance(client.requests[-1], raw.functions.channels.GetChannels)


@pytest.mark.asyncio
async def test_resolve_peer_unknown_peers_raise_peer_id_invalid(resolving_client):
    client = resolving_client

    with pytest.raises(errors.PeerIdInvalid):
        await client.resolve_peer("+1 999 999")  # phone numbers are never looked up on Telegram

    client.responses = [[]]  # Telegram doesn't know the user either
    with pytest.raises(errors.PeerIdInvalid):
        await client.resolve_peer(9999)


@pytest.mark.asyncio
async def test_resolve_peer_needs_a_started_client():
    client = PeerResolvingClient()

    with pytest.raises(ConnectionError):
        await client.resolve_peer("me")


# ---------------------------------------------------------------------------------------------------------------
# Media is sent once
# ---------------------------------------------------------------------------------------------------------------

MEDIA = {
    "animation": FileType.ANIMATION, "audio": FileType.AUDIO, "document": FileType.DOCUMENT, "photo": FileType.PHOTO,
    "sticker": FileType.STICKER, "video": FileType.VIDEO, "video_note": FileType.VIDEO_NOTE, "voice": FileType.VOICE,
}


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", MEDIA)
async def test_media_is_sent_once_whatever_telegram_answers(client, kind):
    photo = dict(volume_id=0, local_id=0, thumbnail_source=ThumbnailSource.THUMBNAIL, thumbnail_size="x",
                 thumbnail_file_type=FileType.PHOTO) if kind == "photo" else {}
    file_id = FileId(file_type=MEDIA[kind], dc_id=2, media_id=1, access_hash=1, file_reference=b"r", **photo).encode()
    # An answer without the message. The request was sent again until one had it
    client.responses = [updates(T.UpdateMessageID(id=5, random_id=1)), RuntimeError("sent again")]

    assert await getattr(client, f"send_{kind}")(USER_ID, file_id) is None
    assert [type(r) for r in client.requests] == [raw.functions.messages.SendMedia]


# ---------------------------------------------------------------------------------------------------------------
# get_dialogs: chats whose last message isn't available
# ---------------------------------------------------------------------------------------------------------------

def dialog(user_id, top_message):
    return T.Dialog(
        peer=T.PeerUser(user_id=user_id), top_message=top_message, read_inbox_max_id=0, read_outbox_max_id=0,
        unread_count=0, unread_mentions_count=0, unread_reactions_count=0, unread_poll_votes_count=0,
        notify_settings=T.PeerNotifySettings()
    )


def dialogs_page(*dialogs, messages):
    return T.messages.DialogsSlice(
        count=3, dialogs=list(dialogs), messages=messages, chats=[], users=[raw_user(i) for i in (21, 22, 23)]
    )


async def dialog_ids(client):
    return [i.chat.id async for i in client.get_dialogs()]


@pytest.mark.asyncio
async def test_get_dialogs_goes_on_after_a_chat_without_its_last_message(client):
    client.responses = [
        dialogs_page(dialog(21, 5), dialog(22, 6),
                     messages=[message(5, T.PeerUser(user_id=21)), T.MessageEmpty(id=6)]),
        dialogs_page(dialog(22, 6), dialog(23, 7),
                     messages=[T.MessageEmpty(id=6), message(7, T.PeerUser(user_id=23))]),
        dialogs_page(messages=[]),
    ]

    # AttributeError: 'NoneType' object has no attribute 'id'
    assert await dialog_ids(client) == [21, 22, 23]

    # The next page starts after the last chat whose date is known, so a chat can come up twice
    first, second, third = client.requests
    assert (first.offset_id, second.offset_id, third.offset_id) == (0, 5, 7)
    assert second.offset_peer.user_id == 21 and third.offset_peer.user_id == 23


@pytest.mark.asyncio
async def test_get_dialogs_ends_when_no_last_message_is_available(client):
    client.responses = [dialogs_page(dialog(21, 5), dialog(22, 6), messages=[])]

    assert await dialog_ids(client) == [21, 22]
    assert len(client.requests) == 1


# ---------------------------------------------------------------------------------------------------------------
# promote_chat_member in basic groups
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("privileges, is_admin", [
    (None, True), (types.ChatPrivileges(can_manage_chat=False, can_pin_messages=True), True),
    (types.ChatPrivileges(can_manage_chat=False), False)
], ids=["default", "one-privilege", "none"])
async def test_members_of_basic_groups_can_be_promoted(client, privileges, is_admin):
    # Basic groups have no single privileges. The request for supergroups and channels was sent, which can't work
    assert await client.promote_chat_member(-55, USER_ID, privileges) is True

    (request,) = client.requests
    assert isinstance(request, raw.functions.messages.EditChatAdmin)
    assert request.chat_id == 55 and request.is_admin is is_admin
    assert isinstance(request.user_id, T.InputUser) and request.user_id.user_id == USER_ID


# ---------------------------------------------------------------------------------------------------------------
# Restricting members and chats
# ---------------------------------------------------------------------------------------------------------------

MEDIA_RIGHTS = {"embed_links", "send_audios", "send_docs", "send_games", "send_gifs", "send_inline", "send_photos",
                "send_polls", "send_roundvideos", "send_stickers", "send_videos", "send_voices"}
OTHER_RIGHTS = {"change_info", "invite_users", "pin_messages", "manage_topics"}


async def denied_rights(client, method, permissions, **chat_denies):
    """What a restriction denies in a chat that denies *chat_denies* to everyone"""
    chat = T.Channel(id=CHANNEL_RAW_ID, access_hash=9, title="Chat", photo=T.ChatPhotoEmpty(), date=1, megagroup=True,
                     default_banned_rights=T.ChatBannedRights(until_date=0, **chat_denies))
    client.responses = [T.messages.ChatFull(
        full_chat=T.ChannelFull(
            id=CHANNEL_RAW_ID, about="", read_inbox_max_id=0, read_outbox_max_id=0, unread_count=0,
            chat_photo=T.PhotoEmpty(id=0), notify_settings=T.PeerNotifySettings(), bot_info=[], pts=1
        ), chats=[chat], users=[]
    )] if permissions.all_perms is None else []
    client.responses.append(updates(chats=[chat]))

    if method == "member":
        await client.restrict_chat_member(CHANNEL_ID, USER_ID, permissions)
    else:
        await client.set_chat_permissions(CHANNEL_ID, permissions)

    rights = client.requests[-1].banned_rights
    return {name for name in rights.__slots__ if getattr(rights, name) is True}


@pytest.mark.asyncio
async def test_a_member_restricted_to_text_can_only_send_text(client):
    # The example in the docs. It denied nothing: such a request lifts every restriction the user had
    permissions = types.ChatPermissions(can_send_messages=True)

    assert await denied_rights(client, "member", permissions) == MEDIA_RIGHTS


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["member", "chat"])
async def test_without_messages_nothing_can_be_sent(client, method):
    # Photos, stickers, files and links stayed allowed
    permissions = types.ChatPermissions(can_send_messages=False)

    assert await denied_rights(client, method, permissions) == MEDIA_RIGHTS | {"send_plain"}


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["member", "chat"])
async def test_a_single_right_is_denied_among_allowed_media(client, method):
    permissions = types.ChatPermissions(
        can_send_messages=True, can_send_media_messages=True, can_send_stickers=False, can_send_polls=False
    )

    # Allowing media as a whole allowed these as well
    assert await denied_rights(client, method, permissions) == {"send_stickers", "send_polls"}


@pytest.mark.asyncio
async def test_a_single_right_is_allowed_besides_text(client):
    permissions = types.ChatPermissions(can_send_messages=True, can_send_photos=True)

    assert await denied_rights(client, "member", permissions) == MEDIA_RIGHTS - {"send_photos"}


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["member", "chat"])
async def test_denying_all_media_wins_over_a_single_allowed_right(client, method):
    # When in doubt, the stricter one: rights read from a chat can contradict each other like this
    permissions = types.ChatPermissions(can_send_plain=True, can_send_media_messages=False, can_send_photos=True)

    assert await denied_rights(client, method, permissions) == MEDIA_RIGHTS


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["member", "chat"])
async def test_rights_that_are_not_given_stay_like_the_chats(client, method):
    # What Hawk Filter Bot and Hawk User Bot do: single rights, the others as they are
    permissions = types.ChatPermissions(can_send_plain=True, can_send_stickers=True, can_send_gifs=False)

    assert await denied_rights(
        client, method, permissions, send_stickers=True, send_photos=True, pin_messages=True
    ) == {"send_gifs", "send_photos", "pin_messages"}


@pytest.mark.asyncio
async def test_chat_media_stays_as_it_is_when_text_is_allowed(client):
    permissions = types.ChatPermissions(can_send_messages=True)

    assert await denied_rights(client, "chat", permissions, send_plain=True, send_photos=True) == {"send_photos"}


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["member", "chat"])
async def test_the_given_permissions_are_not_changed(client, method):
    # One object used for several chats took the first chat's media rights to all the others
    permissions = types.ChatPermissions(can_send_messages=True)
    before = dict(vars(permissions))

    await denied_rights(client, method, permissions)

    assert vars(permissions) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["member", "chat"])
@pytest.mark.parametrize("permissions, denied", [
    (types.ChatPermissions(), {"send_messages", "send_media", "send_polls", "embed_links", "send_inline"} | OTHER_RIGHTS),
    (types.ChatPermissions(all_perms=True), set()),
], ids=["nothing", "everything"])
async def test_all_rights_at_once(client, method, permissions, denied):
    assert await denied_rights(client, method, permissions) == denied


# ---------------------------------------------------------------------------------------------------------------
# Subscriptions
# ---------------------------------------------------------------------------------------------------------------

def subscription_form():
    return T.payments.PaymentFormStars(
        form_id=42, bot_id=BOT_ID, title="t", description="d", users=[],
        invoice=T.Invoice(currency="XTR", prices=[T.LabeledPrice(label="x", amount=50)], subscription_period=2592000)
    )


@pytest.mark.asyncio
async def test_a_subscription_is_not_paid_like_a_single_payment(client):
    client.responses = [subscription_form()]

    # max_star_count agrees to one payment, not to the same amount every 30 days
    with pytest.raises(ValueError, match="every 30 days.*allow_subscription"):
        await client.send_payment_form(invoice_link="slug", max_star_count=50)

    assert [type(r) for r in client.requests] == [raw.functions.payments.GetPaymentForm]


@pytest.mark.asyncio
async def test_a_subscription_is_paid_when_allowed(client):
    client.responses = [subscription_form(), T.payments.PaymentResult(updates=updates())]

    await client.send_payment_form(invoice_link="slug", max_star_count=50, allow_subscription=True)

    assert isinstance(client.requests[-1], raw.functions.payments.SendStarsForm)


@pytest.mark.asyncio
async def test_a_subscription_is_not_paid_above_the_maximum_either(client):
    client.responses = [subscription_form()]

    with pytest.raises(ValueError, match="nothing was paid"):
        await client.send_payment_form(invoice_link="slug", max_star_count=49, allow_subscription=True)

    assert len(client.requests) == 1


# ---------------------------------------------------------------------------------------------------------------
# get_payment_form reads every kind of payment form
# ---------------------------------------------------------------------------------------------------------------

def invoice(currency="XTR", *amounts):
    return T.Invoice(
        currency=currency, test=True, prices=[T.LabeledPrice(label="Price", amount=amount) for amount in amounts]
    )


@pytest.mark.asyncio
async def test_get_payment_form_for_a_regular_invoice(client):
    client.responses = [T.payments.PaymentForm(
        form_id=42, bot_id=BOT_ID, title="Title", description="Description", invoice=invoice("EUR", 900, 100),
        provider_id=USER_ID, url="https://example.com", users=[raw_user(BOT_ID), raw_user(USER_ID)],
    )]

    # AttributeError: the invoice of a payment form was read like the invoice in a message, which has other fields
    form = await client.get_payment_form(invoice_link="slug")

    assert (form.id, form.title, form.description, form.url) == (42, "Title", "Description", "https://example.com")
    assert (form.bot.id, form.provider.id) == (BOT_ID, USER_ID)
    assert (form.invoice.title, form.invoice.description) == ("Title", "Description")
    # What is paid is the sum of the prices
    assert (form.invoice.currency, form.invoice.total_amount, form.invoice.test) == ("EUR", 1000, True)


@pytest.mark.asyncio
async def test_get_payment_form_for_telegram_stars(client):
    client.responses = [T.payments.PaymentFormStars(
        form_id=42, bot_id=BOT_ID, title="Title", description="Description", invoice=invoice("XTR", 50),
        users=[raw_user(BOT_ID)],
    )]

    form = await client.get_payment_form(chat_id=USER_ID, message_id=5)

    assert (form.id, form.bot.id, form.provider) == (42, BOT_ID, None)
    assert (form.invoice.title, form.invoice.currency, form.invoice.total_amount) == ("Title", "XTR", 50)


@pytest.mark.asyncio
async def test_get_payment_form_for_a_gift(client):
    # These have neither a bot nor a title
    client.responses = [gift_payment_form(25)]

    form = await client.get_payment_form(invoice_link="slug")

    assert (form.id, form.bot, form.title, form.description) == (42, None, None, None)
    assert (form.invoice.currency, form.invoice.total_amount) == ("XTR", 25)
    assert isinstance(form.raw, T.payments.PaymentFormStarGift)


# ---------------------------------------------------------------------------------------------------------------
# Gifts owned by channels
# ---------------------------------------------------------------------------------------------------------------

CHANNEL_GIFT = T.InputSavedStarGiftChat(
    peer=T.InputPeerChannel(channel_id=CHANNEL_RAW_ID, access_hash=9), saved_id=7
)


@pytest.mark.asyncio
async def test_set_gift_resale_price_finds_the_channel_of_a_gift(client):
    await client.set_gift_resale_price(f"{CHANNEL_ID}_7", 100)

    # The id was looked up as text, which is a phone number or username: MongoDB sessions never found the channel
    assert client.requests[0].stargift == CHANNEL_GIFT


@pytest.mark.asyncio
async def test_set_pinned_gifts_accepts_every_kind_of_gift_id(client):
    await client.set_pinned_gifts("me", [f"{CHANNEL_ID}_7", "123", "https://t.me/nft/Gift-1"])

    # OverflowError: int() ignores underscores, so the gift of a channel was read as one very long message id
    assert client.requests[0].stargift == [
        CHANNEL_GIFT, T.InputSavedStarGiftUser(msg_id=123), T.InputSavedStarGiftSlug(slug="Gift-1")
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("gift_id", ["12_34", "-100_", "gift", "", "-5"])
async def test_gift_ids_that_make_no_sense_are_refused(client, gift_id):
    with pytest.raises(ValueError, match="gift"):
        await client.set_pinned_gifts("me", [gift_id])

    with pytest.raises(ValueError, match="gift"):
        await client.set_gift_resale_price(gift_id, 100)

    assert client.requests == []


# ---------------------------------------------------------------------------------------------------------------
# Files sent as file objects don't tell the folder they are in
# ---------------------------------------------------------------------------------------------------------------

UPLOADED_MEDIA = T.MessageMediaDocument(document=T.Document(
    id=1, access_hash=2, file_reference=b"ref", date=1, mime_type="video/mp4", size=10, dc_id=2, attributes=[]
))


@pytest.mark.asyncio
@pytest.mark.parametrize("send, responses", [
    (lambda client, file: client.send_document(USER_ID, file), [updates()]),
    (lambda client, file: client.send_audio(USER_ID, file), [updates()]),
    (lambda client, file: client.send_video(USER_ID, file), [updates()]),
    (lambda client, file: client.send_animation(USER_ID, file), [updates()]),
    (lambda client, file: client.send_sticker(USER_ID, file), [updates()]),
    (lambda client, file: client.send_media_group(USER_ID, [types.InputMediaDocument(file)]),
     [UPLOADED_MEDIA, updates()]),
    (lambda client, file: client.send_media_group(USER_ID, [types.InputMediaAudio(file)]),
     [UPLOADED_MEDIA, updates()]),
    (lambda client, file: client.send_media_group(USER_ID, [types.InputMediaVideo(file)]),
     [UPLOADED_MEDIA, updates()]),
    (lambda client, file: client.send_paid_media(USER_ID, 5, [types.InputMediaVideo(file)]),
     [UPLOADED_MEDIA, updates()]),
], ids=["document", "audio", "video", "animation", "sticker", "group-document", "group-audio", "group-video", "paid"])
async def test_the_folder_of_an_open_file_is_not_sent(client, tmp_path, send, responses):
    folder = tmp_path / "private_folder"
    folder.mkdir()
    (folder / "report.mp4").write_bytes(b"data")
    client.responses = responses

    async def save_file(*args, **kwargs):
        return T.InputFile(id=1, parts=1, name="", md5_checksum="")

    client.save_file = save_file

    with open(folder / "report.mp4", "rb") as file:
        await send(client, file)

    sent = b"".join(request.write() for request in client.requests)
    # Everyone who got the file could see where it is on the sender's computer, with the name of the user
    assert b"report.mp4" in sent
    assert b"private_folder" not in sent


@pytest.mark.asyncio
@pytest.mark.parametrize("media_type", [types.InputMediaVideo, types.InputMediaAnimation], ids=["video", "animation"])
@pytest.mark.parametrize("source", ["path", "url", "file-object"])
async def test_send_paid_media_sends_videos(client, tmp_path, media_type, source):
    (tmp_path / "clip.mp4").write_bytes(b"data")
    media = {
        "path": str(tmp_path / "clip.mp4"), "url": "https://example.com/clip.mp4", "file-object": BytesIO(b"data")
    }[source]
    client.responses = [UPLOADED_MEDIA, updates()]

    async def save_file(path, *args, **kwargs):
        return path and T.InputFile(id=1, parts=1, name="", md5_checksum="")

    client.save_file = save_file

    # AttributeError: it read a cover and a start time, which these types don't have
    await client.send_paid_media(USER_ID, 5, [media_type(media)])

    upload, send = client.requests
    assert upload.media.video_cover is None
    assert send.media.stars_amount == 5 and len(send.media.extended_media) == 1
