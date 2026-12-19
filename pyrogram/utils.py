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

import asyncio
import base64
import functools
import hashlib
import re
import os
import struct
import time
from concurrent.futures.thread import ThreadPoolExecutor
from datetime import datetime, timezone
from getpass import getpass
from typing import Union, List, Dict, Optional, Any, Callable, TypeVar
from types import SimpleNamespace

import pyrogram
from pyrogram import raw, enums, types
from pyrogram.types.messages_and_media.message import Str
from pyrogram.crypto.prime import CURRENT_DH_PRIME
from pyrogram.errors import SecurityCheckMismatch
from pyrogram.file_id import FileId, FileType, PHOTO_TYPES, DOCUMENT_TYPES


PyromodConfig = SimpleNamespace(
    timeout_handler=None,
    stopped_handler=None,
    throw_exceptions=True,
    unallowed_click_alert=True,
    unallowed_click_alert_text=("[pyromod] You're not expected to click this button."),
)


def rnd_id() -> int:
    """A random 64-bit identifier: a message's random_id, an uploaded file's id, a poll's id and the like.

    Telegram keeps one message per random_id, so two senders must never pick the same one. These used to be msg_ids,
    whose value is the current second plus a counter that restarts every second: the first message any process sent
    in a given second had the same random_id as every other process's first message in that second, and when two of
    them landed in the same chat at once (a bot answering a command the moment it was sent) Telegram refused the
    second with RANDOM_ID_DUPLICATE.
    """
    return int.from_bytes(os.urandom(8), "big", signed=True)


def get_event_loop() -> asyncio.AbstractEventLoop:
    """Return the running event loop, else the current one, creating and setting a new loop when there's none.

    Since Python 3.14 :func:`asyncio.get_event_loop` no longer creates a loop: it raises RuntimeError when no loop
    is set, e.g. in a new thread or after :func:`asyncio.run` has returned (it resets the current loop to None).
    """
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        pass

    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = None

    if loop is None or loop.is_closed():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    return loop


class ProgressThrottle:
    """Decide which progress callbacks of a transfer to make, at most one every *interval* seconds.

    The first and the last are always made. With *interval* None every callback is made.
    """

    clock = staticmethod(time.monotonic)

    def __init__(self, interval: Optional[float] = None):
        if interval is not None and not interval >= 0:
            raise ValueError(f"progress_interval must be None or a number of seconds >= 0, not {interval!r}")

        self.interval = interval
        self.last = None

    def __call__(self, is_last: bool = False) -> bool:
        if self.interval is None:
            return True

        now = self.clock()

        if is_last or self.last is None or now - self.last >= self.interval:
            self.last = now
            return True

        return False


async def ainput(prompt: str = "", *, hide: bool = False):
    """Just like the built-in input, but async"""
    with ThreadPoolExecutor(1) as executor:
        func = functools.partial(getpass if hide else input, prompt)
        return await asyncio.get_running_loop().run_in_executor(executor, func)


def get_input_media_from_file_id(
    file_id: str,
    expected_file_type: FileType = None,
    ttl_seconds: int = None,
    has_spoiler: bool = None
) -> Union["raw.types.InputMediaPhoto", "raw.types.InputMediaDocument"]:
    try:
        decoded = FileId.decode(file_id)
    except Exception:
        raise ValueError(
            f'Failed to decode "{file_id}". The value does not represent an existing local file, '
            f"HTTP URL, or valid file id."
        )

    file_type = decoded.file_type

    if expected_file_type is not None and file_type != expected_file_type:
        raise ValueError(f"Expected {expected_file_type.name}, got {file_type.name} file id instead")

    if file_type in (FileType.THUMBNAIL, FileType.CHAT_PHOTO):
        raise ValueError(f"This file id can only be used for download: {file_id}")

    if file_type in PHOTO_TYPES:
        return raw.types.InputMediaPhoto(
            id=raw.types.InputPhoto(
                id=decoded.media_id,
                access_hash=decoded.access_hash,
                file_reference=decoded.file_reference
            ),
            spoiler=has_spoiler,
            ttl_seconds=ttl_seconds
        )

    if file_type in DOCUMENT_TYPES:
        return raw.types.InputMediaDocument(
            id=raw.types.InputDocument(
                id=decoded.media_id,
                access_hash=decoded.access_hash,
                file_reference=decoded.file_reference
            ),
            spoiler=has_spoiler,
            ttl_seconds=ttl_seconds
        )

    raise ValueError(f"Unknown file id: {file_id}")


async def parse_messages(
    client,
    messages: "raw.types.messages.Messages",
    replies: int = 1,
    business_connection_id: str = None,
    is_scheduled: bool = False
) -> List["types.Message"]:
    users = {i.id: i for i in messages.users}
    chats = {i.id: i for i in messages.chats}
    if hasattr(messages, "topics"):
        topics = {i.id: i for i in messages.topics}
    else:
        topics = None
    if not messages.messages:
        return types.List()

    parsed_messages = []

    for message in messages.messages:
        parsed_messages.append(await types.Message._parse(client, message, users, chats, topics, replies=0, business_connection_id=business_connection_id))

    if replies:
        if not is_scheduled:
            messages_with_replies = {
                i.id: i.reply_to.reply_to_msg_id
                for i in messages.messages
                if (
                    not isinstance(i, raw.types.MessageEmpty)
                    and i.reply_to
                    and isinstance(i.reply_to, raw.types.MessageReplyHeader)
                    and i.reply_to.reply_to_msg_id is not None
                )
            }

            message_reply_to_story = {
                i.id: {'user_id': i.reply_to.user_id, 'story_id': i.reply_to.story_id}
                for i in messages.messages
                if not isinstance(i, raw.types.MessageEmpty) and i.reply_to and isinstance(i.reply_to, raw.types.MessageReplyStoryHeader)
            }

            if messages_with_replies:
                # We need a chat id, but some messages might be empty (no chat attribute available)
                # Scan until we find a message with a chat available (there must be one, because we are fetching replies)
                for m in parsed_messages:
                    if m.chat:
                        chat_id = m.chat.id
                        break
                else:
                    chat_id = 0

                reply_messages = await client.get_messages(
                    chat_id,
                    reply_to_message_ids=messages_with_replies.keys(),
                    replies=replies - 1
                )

                for message in parsed_messages:
                    reply_id = messages_with_replies.get(message.id, None)

                    for reply in reply_messages:
                        if reply.id == reply_id:
                            if not reply.forum_topic_created:
                                message.reply_to_message = reply
            if message_reply_to_story:
                for m in parsed_messages:
                    if m.chat:
                        chat_id = m.chat.id
                        break
                else:
                    chat_id = 0

                reply_messages = {}
                for msg_id in message_reply_to_story.keys():
                    reply_messages[msg_id] = await client.get_stories(
                        message_reply_to_story[msg_id]['user_id'],
                        message_reply_to_story[msg_id]['story_id']
                    )

                for message in parsed_messages:
                    if message.id in reply_messages:
                        message.reply_to_story = reply_messages[message.id]
        else:
            for message in parsed_messages:
                if (
                    message.reply_to_message_id
                    and not message.external_reply
                ):
                    message.reply_to_message = await client.get_messages(
                        message.chat.id,
                        message_ids=message.reply_to_message_id,
                        replies=replies - 1
                    )

    return types.List(parsed_messages)


def parse_deleted_messages(client, update, business_connection_id: str = None) -> List["types.Message"]:
    messages = update.messages
    channel_id = getattr(update, "channel_id", None)

    parsed_messages = []

    for message in messages:
        parsed_messages.append(
            types.Message(
                id=message,
                chat=types.Chat(
                    id=get_channel_id(channel_id),
                    type=enums.ChatType.CHANNEL,
                    client=client
                ) if channel_id is not None else None,
                business_connection_id=business_connection_id,
                client=client
            )
        )

    return types.List(parsed_messages)


def pack_inline_message_id(msg_id: "raw.base.InputBotInlineMessageID"):
    if isinstance(msg_id, raw.types.InputBotInlineMessageID):
        inline_message_id_packed = struct.pack(
            "<iqq",
            msg_id.dc_id,
            msg_id.id,
            msg_id.access_hash
        )
    else:
        inline_message_id_packed = struct.pack(
            "<iqiq",
            msg_id.dc_id,
            msg_id.owner_id,
            msg_id.id,
            msg_id.access_hash
        )

    return base64.urlsafe_b64encode(inline_message_id_packed).decode().rstrip("=")


def unpack_inline_message_id(inline_message_id: str) -> "raw.base.InputBotInlineMessageID":
    padded = inline_message_id + "=" * (-len(inline_message_id) % 4)
    decoded = base64.urlsafe_b64decode(padded)

    if len(decoded) == 20:
        unpacked = struct.unpack("<iqq", decoded)

        return raw.types.InputBotInlineMessageID(
            dc_id=unpacked[0],
            id=unpacked[1],
            access_hash=unpacked[2]
        )
    else:
        unpacked = struct.unpack("<iqiq", decoded)

        return raw.types.InputBotInlineMessageID64(
            dc_id=unpacked[0],
            owner_id=unpacked[1],
            id=unpacked[2],
            access_hash=unpacked[3]
        )


MIN_CHANNEL_ID = -100999999999999
MAX_CHANNEL_ID = -1000000000000
MIN_CHAT_ID = -999999999999
MAX_USER_ID = 999999999999


def get_raw_peer_id(
        peer: Union[
            raw.base.Peer,
            raw.base.RequestedPeer,
            raw.base.InputPeer
        ]
    ) -> Optional[int]:
    """Get the raw peer id from a Peer object"""
    if (
        isinstance(peer, raw.types.PeerUser)
        or isinstance(peer, raw.types.RequestedPeerUser)
        or isinstance(peer, raw.types.InputPeerUser)
    ):
        return peer.user_id

    if (
        isinstance(peer, raw.types.PeerChat)
        or isinstance(peer, raw.types.RequestedPeerChat)
        or isinstance(peer, raw.types.InputPeerChat)
    ):
        return peer.chat_id

    if (
        isinstance(peer, raw.types.PeerChannel)
        or isinstance(peer, raw.types.RequestedPeerChannel)
        or isinstance(peer, raw.types.InputPeerChannel)
    ):
        return peer.channel_id

    return None


async def parse_message_from_updates(client: "pyrogram.Client", updates: "raw.base.Updates") -> Optional["types.Message"]:
    """Return the new or edited message contained in the result of a send or edit request, if any"""
    users = {u.id: u for u in getattr(updates, "users", [])}
    chats = {c.id: c for c in getattr(updates, "chats", [])}

    for update in getattr(updates, "updates", []):
        if isinstance(update, (
            raw.types.UpdateNewMessage,
            raw.types.UpdateNewChannelMessage,
            raw.types.UpdateNewScheduledMessage,
            raw.types.UpdateEditMessage,
            raw.types.UpdateEditChannelMessage
        )):
            return await types.Message._parse(
                client, update.message, users, chats,
                is_scheduled=isinstance(update, raw.types.UpdateNewScheduledMessage)
            )

    return None


async def parse_poll_from_updates(client: "pyrogram.Client", updates: "raw.base.Updates") -> Optional["types.Poll"]:
    """Return the poll contained in the result of a poll request, if any"""
    users = {u.id: u for u in getattr(updates, "users", [])}

    for update in getattr(updates, "updates", []):
        if isinstance(update, raw.types.UpdateMessagePoll):
            return await types.Poll._parse_update(client, update, users)

    return None


async def invoke_until_done(client: "pyrogram.Client", query: "raw.core.TLObject") -> int:
    """Send a request answered with messages.AffectedHistory until Telegram has done all of it.

    Telegram works through a long history in parts and answers with a positive offset while there's more left,
    asking for the same request again. Returns the number of messages affected by all the parts. Stops if the
    offset doesn't go down, so a server that never finishes can't keep the client sending requests forever.
    """
    count = 0
    offset = None

    while True:
        r = await client.invoke(query)
        count += r.pts_count

        if r.offset <= 0 or (offset is not None and r.offset >= offset):
            return count

        offset = r.offset


async def get_input_saved_star_gift(client: "pyrogram.Client", owned_gift_id: str) -> "raw.base.InputSavedStarGift":
    """The gift with this id: a message id, "chatID_savedID" for the gift of a channel, or the link of an upgraded gift"""
    if not isinstance(owned_gift_id, str):
        raise ValueError(f"A gift id has to be str, but {type(owned_gift_id)} was provided")

    channel_gift = re.fullmatch(r"(-\d+)_(\d+)", owned_gift_id)
    upgraded_gift = client.UPGRADED_GIFT_RE.match(owned_gift_id)

    if channel_gift:
        return raw.types.InputSavedStarGiftChat(
            # As a number: text is looked up as a username or phone number
            peer=await client.resolve_peer(int(channel_gift.group(1))),
            saved_id=int(channel_gift.group(2))
        )

    if upgraded_gift:
        return raw.types.InputSavedStarGiftSlug(slug=upgraded_gift.group(1))

    # int() alone ignores underscores, which made another gift's id of "12_34"
    if re.fullmatch(r"\d+", owned_gift_id):
        return raw.types.InputSavedStarGiftUser(msg_id=int(owned_gift_id))

    raise ValueError(f'"{owned_gift_id}" is not a gift id: pass a message id, "chatID_savedID" or a gift link')


async def pay_stars_invoice(
    client: "pyrogram.Client",
    invoice: "raw.base.InputInvoice",
    max_star_count: Optional[int],
    business_connection_id: Optional[str] = None,
    allow_subscription: bool = False
) -> "raw.base.payments.PaymentResult":
    """Pay an invoice in Telegram Stars, unless it costs more than *max_star_count*.

    The caller decides how much may be spent, and the price in the payment form (which can change at any time, e.g. a
    resale price) is checked before anything is paid. With no *max_star_count*, nothing is paid and the error says
    the price. An invoice that starts a subscription, which costs the same again every period, is only paid with
    *allow_subscription*. With *business_connection_id*, both requests are made on behalf of that business account. Returns the
    result of the payment.
    """
    def on_behalf(query):
        if business_connection_id is None:
            return query

        return raw.functions.InvokeWithBusinessConnection(connection_id=business_connection_id, query=query)

    form = await client.invoke(on_behalf(raw.functions.payments.GetPaymentForm(invoice=invoice)))
    form_invoice = getattr(form, "invoice", None)

    if form_invoice is None or form_invoice.currency != "XTR":
        raise ValueError("The payment form isn't a Telegram Stars invoice, nothing was paid")

    star_count = sum(price.amount for price in form_invoice.prices)

    if max_star_count is None:
        raise ValueError(
            f"This costs {star_count} Telegram Stars: pass max_star_count to agree to pay it. Nothing was paid"
        )

    if star_count > max_star_count:
        raise ValueError(
            f"This costs {star_count} Telegram Stars, more than max_star_count ({max_star_count}): nothing was paid"
        )

    if form_invoice.subscription_period and not allow_subscription:
        raise ValueError(
            f"This is a subscription that costs {star_count} Telegram Stars every "
            f"{form_invoice.subscription_period / 86400:g} days: pass allow_subscription=True to agree to it. "
            f"Nothing was paid"
        )

    return await client.invoke(on_behalf(raw.functions.payments.SendStarsForm(form_id=form.form_id, invoice=invoice)))


WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in "123456789¹²³"),
    *(f"LPT{i}" for i in "123456789¹²³"),
}


def sanitize_file_name(file_name: str) -> str:
    """Reduce a file name to a single, safe path component (CWE-22: Path Traversal).

    File names chosen by other users must never contain directories. Both "/" and "\\" are treated as path
    separators on every platform, since "\\" is a regular character on Linux and macOS but a separator on Windows.
    Returns an empty string if nothing usable is left.
    """
    if not file_name:
        return ""

    # Keep only the last path component, splitting on both kinds of separator
    file_name = re.split(r"[\\/]", file_name)[-1]

    # Remove null bytes and other control characters
    file_name = "".join(c for c in file_name if c >= " " and c != "\x7f")

    if os.name == "nt":
        # Characters Windows doesn't allow in names would make the download fail. A colon would also write to an
        # NTFS alternate data stream.
        file_name = re.sub(r'[<>:"|?*]', "_", file_name)

        # Windows drops trailing dots and spaces, so "a.txt." would silently become "a.txt"
        file_name = file_name.rstrip(". ")

        # Device names are reserved, with any extension: "NUL.zip" would be thrown away, "CON" written to the console
        if file_name.split(".")[0].rstrip(" ").upper() in WINDOWS_RESERVED_NAMES:
            file_name = "_" + file_name

    if file_name.strip() in ("", ".", ".."):
        return ""

    return file_name


def get_file_name(file: Any, default: Optional[str] = None) -> Optional[str]:
    """The name of a file object without its folder, *default* if it has none.

    The name of a file opened from disk is the path it was opened with, which tells others e.g. the user's name.
    """
    name = getattr(file, "name", None)

    # The name of a file opened by its descriptor is a number
    if not isinstance(name, (str, bytes, os.PathLike)):
        return default

    return os.path.basename(os.fsdecode(name)) or default


def reserve_free_file_path(file_path: str) -> str:
    """Create an empty file at *file_path*, or at "name (1).ext", "name (2).ext"... if it exists, and return its path.

    The file is created exclusively, so two downloads with the same name can't both get the same free path.
    """
    root, extension = os.path.splitext(file_path)
    candidate = file_path
    number = 0

    while True:
        try:
            os.close(os.open(candidate, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666))
        except FileExistsError:
            number += 1
            candidate = f"{root} ({number}){extension}"
        else:
            return candidate


def get_input_channel(peer: "raw.base.InputPeer") -> "raw.types.InputChannel":
    """Convert a resolved channel peer (as returned by resolve_peer) into an InputChannel"""
    if isinstance(peer, raw.types.InputPeerChannel):
        return raw.types.InputChannel(channel_id=peer.channel_id, access_hash=peer.access_hash)

    raise ValueError("The chat_id must belong to a supergroup, channel or community")


def get_input_user(peer: "raw.base.InputPeer") -> "raw.base.InputUser":
    """Convert a resolved user peer (as returned by resolve_peer) into an InputUser"""
    if isinstance(peer, raw.types.InputPeerSelf):
        return raw.types.InputUserSelf()

    if isinstance(peer, raw.types.InputPeerUser):
        return raw.types.InputUser(user_id=peer.user_id, access_hash=peer.access_hash)

    raise ValueError("The user_id must belong to a user")


def get_peer_id(peer: Union[raw.base.Peer, raw.base.InputPeer]) -> int:
    """Get the non-raw peer id from a Peer object"""
    if (
        isinstance(peer, raw.types.PeerUser)
        or isinstance(peer, raw.types.InputPeerUser)
    ):
        return peer.user_id

    if (
        isinstance(peer, raw.types.PeerChat)
        or isinstance(peer, raw.types.InputPeerChat)
    ):
        return -peer.chat_id

    if (
        isinstance(peer, raw.types.PeerChannel)
        or isinstance(peer, raw.types.InputPeerChannel)
    ):
        return MAX_CHANNEL_ID - peer.channel_id

    raise ValueError(f"Peer type invalid: {peer}")


def get_peer_type(peer_id: int) -> str:
    if peer_id < 0:
        if MIN_CHAT_ID <= peer_id:
            return "chat"

        if MIN_CHANNEL_ID <= peer_id < MAX_CHANNEL_ID:
            return "channel"
    elif 0 < peer_id <= MAX_USER_ID:
        return "user"

    raise ValueError(f"Peer id invalid: {peer_id}")


def get_channel_id(peer_id: int) -> int:
    return MAX_CHANNEL_ID - peer_id


def btoi(b: bytes) -> int:
    return int.from_bytes(b, "big")


def itob(i: int) -> bytes:
    return i.to_bytes(256, "big")


def sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def xor(a: bytes, b: bytes) -> bytes:
    return bytes(i ^ j for i, j in zip(a, b))


def compute_password_hash(
    algo: raw.types.PasswordKdfAlgoSHA256SHA256PBKDF2HMACSHA512iter100000SHA256ModPow,
    password: str
) -> bytes:
    hash1 = sha256(algo.salt1 + password.encode() + algo.salt1)
    hash2 = sha256(algo.salt2 + hash1 + algo.salt2)
    hash3 = hashlib.pbkdf2_hmac("sha512", hash2, algo.salt1, 100000)

    return sha256(algo.salt2 + hash3 + algo.salt2)


def compute_new_password_hash(
    algo: "raw.base.PasswordKdfAlgo",
    password: str
) -> bytes:
    """Compute the hash of a new 2FA password: the SRP verifier g^x mod p that Telegram stores.

    The server's parameters are checked like in compute_password_check(): with a weak prime or generator the stored
    verifier could reveal the password. As required, 32 random bytes are appended to ``algo.salt1``, so *algo* must
    be sent along with the hash.
    """
    if not isinstance(algo, raw.types.PasswordKdfAlgoSHA256SHA256PBKDF2HMACSHA512iter100000SHA256ModPow):
        raise SecurityCheckMismatch("Unknown 2FA password algorithm received from the server")

    if btoi(algo.p) != CURRENT_DH_PRIME or algo.g not in (3, 4, 5, 7):
        raise SecurityCheckMismatch("Unknown 2FA (SRP) parameters received from the server")

    algo.salt1 += os.urandom(32)

    return itob(pow(algo.g, btoi(compute_password_hash(algo, password)), CURRENT_DH_PRIME))


# noinspection PyPep8Naming
def compute_password_check(
    r: raw.types.account.Password,
    password: str
) -> raw.types.InputCheckPasswordSRP:
    algo = r.current_algo

    p_bytes = algo.p
    p = btoi(algo.p)

    g_bytes = itob(algo.g)
    g = algo.g

    B_bytes = r.srp_B
    B = btoi(B_bytes)

    # https://core.telegram.org/api/srp: the server's parameters must be checked before they are used, otherwise
    # weak parameters could make the password recoverable from the proof. Only Telegram's known safe 2048-bit prime
    # with a generator that is valid for it is accepted, and B must be in the safe range.
    if p != CURRENT_DH_PRIME or g not in (3, 4, 5, 7):
        raise SecurityCheckMismatch("Unknown 2FA (SRP) parameters received from the server")

    safety_margin = 2 ** (2048 - 64)

    if not safety_margin < B < p - safety_margin:
        raise SecurityCheckMismatch("Invalid 2FA (SRP) B value received from the server")

    srp_id = r.srp_id

    x_bytes = compute_password_hash(algo, password)
    x = btoi(x_bytes)

    g_x = pow(g, x, p)

    k_bytes = sha256(p_bytes + g_bytes)
    k = btoi(k_bytes)

    kg_x = (k * g_x) % p

    while True:
        a_bytes = os.urandom(256)
        a = btoi(a_bytes)

        A = pow(g, a, p)

        # Regenerate A if it falls outside the safe range
        if not safety_margin < A < p - safety_margin:
            continue

        A_bytes = itob(A)

        u = btoi(sha256(A_bytes + B_bytes))

        if u > 0:
            break

    g_b = (B - kg_x) % p

    ux = u * x
    a_ux = a + ux
    S = pow(g_b, a_ux, p)
    S_bytes = itob(S)

    K_bytes = sha256(S_bytes)

    M1_bytes = sha256(
        xor(sha256(p_bytes), sha256(g_bytes))
        + sha256(algo.salt1)
        + sha256(algo.salt2)
        + A_bytes
        + B_bytes
        + K_bytes
    )

    return raw.types.InputCheckPasswordSRP(srp_id=srp_id, A=A_bytes, M1=M1_bytes)


async def parse_text_entities(
    client: "pyrogram.Client",
    text: str,
    parse_mode: enums.ParseMode,
    entities: List["types.MessageEntity"]
) -> Dict[str, Union[str, List[raw.base.MessageEntity]]]:
    if entities:
        # Inject the client instance because parsing user mentions requires it
        for entity in entities:
            entity._client = client

        entities = [await entity.write() for entity in entities] or None
    else:
        text, entities = (await client.parser.parse(text, parse_mode)).values()

    return {
        "message": text,
        "entities": entities
    }


def zero_datetime() -> datetime:
    return datetime.fromtimestamp(0, timezone.utc)


def timestamp_to_datetime(ts: Optional[int]) -> Optional[datetime]:
    return datetime.fromtimestamp(ts) if ts else None


def datetime_to_timestamp(dt: Optional[datetime]) -> Optional[int]:
    return int(dt.timestamp()) if dt else None

async def run_sync(func: Callable[..., TypeVar("Result")], *args: Any, **kwargs: Any) -> TypeVar("Result"):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, functools.partial(func, *args, **kwargs))

def parse_text_with_entities(client, message: "raw.types.TextWithEntities", users):
    entities = types.List(
        filter(
            lambda x: x is not None,
            [
                types.MessageEntity._parse(client, entity, users)
                for entity in getattr(message, "entities", [])
            ]
        )
    )

    return {
        "text": Str(getattr(message, "text", "")).init(entities) or None,
        "entities": entities or None
    }

async def get_reply_to(
    client: "pyrogram.Client",
    chat_id: Union[int,str] = None,
    reply_to_message_id: int = None,
    reply_to_story_id: int = None,
    message_thread_id: int = None,
    reply_to_monoforum_id: Union[int,str] = None,
    reply_to_chat_id: Union[int,str] = None,
    quote_text: str = None,
    quote_entities: List["types.MessageEntity"] = None,
    quote_offset: int = None,
    parse_mode: "enums.ParseMode" = None,
):
    reply_to = None
    reply_to_chat = None
    if reply_to_monoforum_id:
        peer = await client.resolve_peer(reply_to_monoforum_id)
        reply_to = types.InputReplyToMonoforum(
            monoforum_peer=peer
        )
    elif reply_to_message_id or message_thread_id:
        text, entities = (await parse_text_entities(client, quote_text, parse_mode, quote_entities)).values()
        if reply_to_chat_id is not None:
            reply_to_chat = await client.resolve_peer(reply_to_chat_id)
        reply_to = types.InputReplyToMessage(
            reply_to_message_id=reply_to_message_id,
            message_thread_id=message_thread_id,
            reply_to_chat=reply_to_chat,
            quote_text=text,
            quote_entities=entities,
            quote_offset=quote_offset,
        )
    elif reply_to_story_id:
        peer = await client.resolve_peer(chat_id)
        reply_to = types.InputReplyToStory(
            peer=peer,
            story_id=reply_to_story_id
        )
    return reply_to

def get_first_url(text):
    text = re.sub(r"^\s*(<[\w<>=\s\"]*>)\s*", r"\1", text)
    text = re.sub(r"\s*(</[\w</>]*>)\s*$", r"\1", text)

    matches = re.findall(r"(https?):\/\/([\w_-]+(?:(?:\.[\w_-]+)+))([\w.,@?^=%&:\/~+#-]*[\w@?^=%&\/~+#-])", text)

    return f"{matches[0][0]}://{matches[0][1]}{matches[0][2]}" if matches else None
