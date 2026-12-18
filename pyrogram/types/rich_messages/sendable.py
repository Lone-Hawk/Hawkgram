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

"""Turn the raw content of a received rich message into content that can be sent.

Some raw types only exist in messages that Telegram sends. They are replaced with what TDLib sends instead.
"""

from typing import Any, Dict, Optional

import pyrogram
from pyrogram import raw, utils
from pyrogram.errors import PeerIdInvalid
from pyrogram.raw.core import TLObject

# Texts that Telegram detects by itself in every message: only the text inside them is sent
_DETECTED_TEXTS = (
    raw.types.TextMention,
    raw.types.TextHashtag,
    raw.types.TextBotCommand,
    raw.types.TextCashtag,
    raw.types.TextAutoUrl,
    raw.types.TextAutoEmail,
    raw.types.TextAutoPhone,
    raw.types.TextBankCard,
    raw.types.TextTonAddress,
)


class SendableConverter:
    """Converts raw rich message content. The given objects aren't changed.

    ``mentioned`` has the users mentioned in what was converted so far, which must be sent along with the blocks.
    """

    def __init__(self, client: "pyrogram.Client"):
        self.client = client
        self.mentioned: Dict[int, "raw.base.InputUser"] = {}

    async def _get_user(self, user_id: int) -> Optional["raw.base.InputUser"]:
        """Get a user that can be sent; None if this account has never seen them."""
        try:
            return utils.get_input_user(await self.client.resolve_peer(user_id))
        except PeerIdInvalid:
            return None

    async def convert(self, value: Any) -> Any:
        t = raw.types

        if isinstance(value, list):
            return [await self.convert(item) for item in value]

        if not isinstance(value, TLObject):
            return value

        if isinstance(value, _DETECTED_TEXTS):
            return await self.convert(value.text)

        if isinstance(value, t.TextMentionName):
            text = await self.convert(value.text)
            user = self.mentioned.get(value.user_id) or await self._get_user(value.user_id)

            if user is None:
                return t.TextUrl(text=text, url=f"tg://user?id={value.user_id}", webpage_id=0)

            self.mentioned[value.user_id] = user
            return t.TextMentionName(text=text, user_id=value.user_id)

        if isinstance(value, t.InlineButtonTypeUserProfile):
            user = await self._get_user(value.user_id)

            if user is None:
                return t.InlineButtonTypeUrl(url=f"tg://user?id={value.user_id}")

            return t.InputInlineButtonTypeUserProfile(user_id=user)

        if isinstance(value, t.InlineButtonTypeUrlAuth):
            return t.InputInlineButtonTypeUrlAuth(url=value.url, fwd_text=value.fwd_text, bot=t.InputUserSelf())

        if isinstance(value, t.PageBlockMap):
            geo = value.geo

            return t.InputPageBlockMap(
                geo=(
                    t.InputGeoPoint(lat=geo.lat, long=geo.long, accuracy_radius=geo.accuracy_radius)
                    if isinstance(geo, t.GeoPoint) else t.InputGeoPointEmpty()
                ),
                zoom=value.zoom,
                w=value.w,
                h=value.h,
                caption=await self.convert(value.caption)
            )

        # A block of a newer Telegram version: its content is unknown
        if isinstance(value, t.PageBlockUnsupported):
            return t.PageBlockDivider()

        return type(value)(**{name: await self.convert(getattr(value, name)) for name in value.__slots__})
