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

"""Offline tests for the Telegram API layer 237 update (from layer 229)."""

from types import SimpleNamespace

import pytest

import pyrogram
from pyrogram import enums, raw, types

from .test_layer_229 import BOT_ID, FakeClient, raw_user, wire

T = raw.types


def raw_bot():
    return raw_user(BOT_ID, bot=True)


def client():
    return FakeClient()


def test_layer_is_237():
    assert raw.all.layer == 237


def test_base_type_lives_in_the_namespace_of_its_type():
    # walletStakingInfo has no namespace but returns wallet.StakingInfo: the generator used to register the base
    # type under the constructor's (empty) namespace, so `import pyrogram` failed with ModuleNotFoundError.
    from pyrogram.raw.base.wallet import StakingInfo, StakingPrepared

    assert StakingInfo.__module__ == "pyrogram.raw.base.wallet.staking_info"
    assert StakingPrepared.__module__ == "pyrogram.raw.base.wallet.staking_prepared"
    assert not hasattr(raw.base, "StakingInfo")

    info = wire(T.WalletStakingInfo(apr=4.5, staked=10, available=20, pending_ton=0, round_closes_at=1, halted=True))
    assert isinstance(info, T.WalletStakingInfo)
    assert info.apr == 4.5 and info.halted is True and not info.deposits_closed

    prepared = wire(T.WalletStakingPrepared(destination="EQ...", value=5, body=b"\x01"))
    assert prepared.body == b"\x01"


def test_bot_verification_description_with_entities():
    verification = wire(T.BotVerification(
        bot_id=BOT_ID,
        icon=55,
        description=T.TextWithEntities(
            text="Verified by Verifier",
            entities=[T.MessageEntityBold(offset=0, length=8)]
        )
    ))
    bot = raw_bot()

    parsed = types.BotVerification._parse(client(), verification, {BOT_ID: bot})

    assert parsed.description == "Verified by Verifier"
    assert isinstance(parsed.description, str)
    assert parsed.custom_emoji_id == 55
    assert parsed.bot.id == BOT_ID
    assert len(parsed.description_entities) == 1
    assert parsed.description_entities[0].type == enums.MessageEntityType.BOLD
    assert (parsed.description_entities[0].offset, parsed.description_entities[0].length) == (0, 8)
    assert parsed.description.html == "<b>Verified</b> by Verifier"


def test_bot_verification_empty_and_legacy_description():
    bot = raw_bot()
    empty = wire(T.BotVerification(bot_id=BOT_ID, icon=1, description=T.TextWithEntities(text="", entities=[])))

    parsed = types.BotVerification._parse(client(), empty, {BOT_ID: bot})
    assert parsed.description is None
    assert parsed.description_entities is None

    # An object shaped like the layer 229 constructor (plain string) still parses
    legacy = SimpleNamespace(bot_id=BOT_ID, icon=1, description="Old style")
    parsed = types.BotVerification._parse(client(), legacy, {BOT_ID: bot})
    assert parsed.description == "Old style"
    assert parsed.description_entities is None

    assert types.BotVerification._parse(client(), None, {}) is None


def test_changed_constructors_round_trip():
    # channels.toggleForum gained a required sidebar argument
    request = wire(raw.functions.channels.ToggleForum(
        channel=T.InputChannel(channel_id=1, access_hash=2), enabled=True, tabs=False, sidebar=True
    ))
    assert request.sidebar is True

    # Containers that gained an optional topics vector still parse without it
    difference = wire(T.updates.Difference(
        new_messages=[], new_encrypted_messages=[], other_updates=[], chats=[], users=[],
        state=T.updates.State(pts=1, qts=0, date=1, seq=0, unread_count=0)
    ))
    assert difference.topics == []

    dialogs = wire(T.messages.Dialogs(dialogs=[], messages=[], chats=[], users=[]))
    assert dialogs.topics == []

    # payments.getStarGiftWithdrawalUrl now takes a temporary password instead of the SRP check
    url = wire(raw.functions.payments.GetStarGiftWithdrawalUrl(
        stargift=T.InputSavedStarGiftUser(msg_id=1), tmp_password=b"tmp"
    ))
    assert url.tmp_password == b"tmp"


def test_removed_constructor_is_gone():
    assert not hasattr(T, "InputPasskeyCredentialFirebasePNV")
    assert pyrogram.raw.all.objects.get(0x5b1ccb28) != "pyrogram.raw.types.InputPasskeyCredentialFirebasePNV"


# ---------------------------------------------------------------------------------------------------------------
# New layer 237 objects in incoming messages degrade instead of dropping the update
# ---------------------------------------------------------------------------------------------------------------

def _peer():
    from .test_layer_229 import CHANNEL_RAW_ID
    return T.PeerChannel(channel_id=CHANNEL_RAW_ID)


def _chats():
    from .test_layer_229 import CHANNEL_RAW_ID, raw_channel
    return {CHANNEL_RAW_ID: raw_channel()}


@pytest.mark.asyncio
@pytest.mark.parametrize("action", [
    T.MessageActionBotInvite(inviter_id=BOT_ID),
    T.MessageActionNoPaidMessagesTokenUsed(),
    T.MessageActionGramTransfer(amount=1, peer_address="EQ...", transaction_id="tx"),
    T.MessageActionWalletTonConnectRequest(session_id=1, expires=2),
])
async def test_new_service_actions_parse(action):
    from .test_layer_229 import CHANNEL_ID

    message = await types.Message._parse(FakeClient(), wire(T.MessageService(
        id=1, peer_id=_peer(), date=1, action=action
    )), {BOT_ID: raw_bot()}, _chats())

    # No service type of its own yet: the message still arrives, in its chat, instead of the update being dropped
    assert message.id == 1 and message.chat.id == CHANNEL_ID
    assert message.service is None


@pytest.mark.asyncio
async def test_ton_address_entity_parses_as_unknown():
    # Widget media is covered by tests/test_widgets.py; the TON address entity has no type of its own yet
    message = await types.Message._parse(FakeClient(), wire(T.Message(
        id=2, peer_id=_peer(), date=1, message="Pay EQabc",
        entities=[T.MessageEntityTonAddress(offset=4, length=5)]
    )), {}, _chats())

    assert message.text == "Pay EQabc"
    entity = message.entities[0]
    assert entity.type == enums.MessageEntityType.UNKNOWN and (entity.offset, entity.length) == (4, 5)


def test_new_rich_text_parses():
    rich = wire(T.RichMessage(
        blocks=[T.PageBlockParagraph(text=T.TextTonAddress(text=T.TextPlain(text="EQabc")))],
        photos=[], documents=[]
    ))

    parsed = types.RichMessage._parse(None, rich)

    assert parsed.text == "EQabc"


# ---------------------------------------------------------------------------------------------------------------
# Vectors of objects without fields
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("obj", [
    T.PageListItemBlocks(blocks=[T.PageBlockDivider()]),
    T.PageListOrderedItemBlocks(blocks=[T.PageBlockDivider()]),
    T.PageBlockDetails(title=T.TextEmpty(), blocks=[T.PageBlockDivider(), T.PageBlockDivider()]),
    T.TextConcat(texts=[T.TextEmpty()]),
])
def test_vector_of_objects_without_fields_round_trips(obj):
    # Vector.read used to guess the item type from the bytes left per item: one object without fields at the end
    # of the data (4 bytes) was read as an Int, two (8 bytes) as a Long, and everything after it went wrong.
    assert wire(obj) == wire(wire(obj))
    items = getattr(wire(obj), "blocks", None) or wire(obj).texts
    assert all(isinstance(item, (T.PageBlockDivider, T.TextEmpty)) for item in items)


def test_vector_reads_with_and_without_an_item_type():
    from io import BytesIO

    from pyrogram.raw.core import BoolFalse, BoolTrue, Int, Long, Vector

    def vector(*items: bytes) -> BytesIO:
        return BytesIO(Int(len(items)) + b"".join(items))

    # Bare vectors returned by queries (e.g. messages.GetMessagesViews) have no item type: it is guessed from the
    # bytes left per item
    assert Vector.read(vector(Int(1), Int(-2), Int(3))) == [1, -2, 3]
    assert Vector.read(vector(Long(2 ** 40), Long(-5))) == [2 ** 40, -5]
    assert Vector.read(vector(BoolTrue(), BoolFalse())) == [True, False]
    assert Vector.read(vector(T.PageBlockParagraph(text=T.TextPlain(text="x")).write())) == [
        T.PageBlockParagraph(text=T.TextPlain(text="x"))
    ]
    assert Vector.read(vector()) == []

    # With a type the bytes that follow don't matter: one Int followed by 4 more bytes would be guessed as a Long
    data = BytesIO(Int(1) + Int(7) + Int(99))
    assert Vector.read(data, Int) == [7]
    assert Int.read(data) == 99
