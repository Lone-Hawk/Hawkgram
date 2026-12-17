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

from typing import List, Optional

from pyrogram import raw, types, utils
from ..object import Object


class BotVerification(Object):
    """Information about bot verification.

    Parameters:
        bot (:obj:`~pyrogram.types.User`):
            Bot that verified this user.

        custom_emoji_id (``int``):
            Custom emoji icon identifier.

        description (``str``, *optional*):
            Additional description about the verification.

        description_entities (List of :obj:`~pyrogram.types.MessageEntity`, *optional*):
            Special entities like usernames, URLs, bot commands, etc. that appear in the description.
    """

    def __init__(
        self,
        *,
        bot: "types.User",
        custom_emoji_id: int,
        description: str = None,
        description_entities: List["types.MessageEntity"] = None
    ):
        self.bot = bot
        self.custom_emoji_id = custom_emoji_id
        self.description = description
        self.description_entities = description_entities

    @staticmethod
    def _parse(
        client,
        verification: "raw.types.BotVerification",
        users
    ) -> Optional["BotVerification"]:
        if not verification:
            return None

        description = getattr(verification, "description", None)

        # Layer 237 sends a TextWithEntities; older layers sent a plain string.
        if isinstance(description, str):
            description, description_entities = description or None, None
        else:
            description, description_entities = utils.parse_text_with_entities(
                client, description, users
            ).values()

        return BotVerification(
            bot=types.User._parse(client, users.get(verification.bot_id)),
            custom_emoji_id=verification.icon,
            description=description,
            description_entities=description_entities
        )
