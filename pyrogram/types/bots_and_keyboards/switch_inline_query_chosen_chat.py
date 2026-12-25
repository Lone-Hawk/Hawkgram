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

from typing import List, Optional

from pyrogram import raw

from ..object import Object


class SwitchInlineQueryChosenChat(Object):
    """An inline query for a button that lets the user choose a chat, limited to some kinds of chat.

    Allow at least one kind.

    Parameters:
        query (``str``, *optional*):
            The inline query written in the chosen chat, after the bot's username. Can be empty.

        allow_user_chats (``bool``, *optional*):
            Pass True to allow private chats with users.

        allow_bot_chats (``bool``, *optional*):
            Pass True to allow private chats with bots.

        allow_group_chats (``bool``, *optional*):
            Pass True to allow groups and supergroups.

        allow_channel_chats (``bool``, *optional*):
            Pass True to allow channels.

        allow_same_bot_chat (``bool``, *optional*):
            Pass True to allow the private chat with the bot that sent the button.
    """

    def __init__(
        self,
        query: str = "",
        allow_user_chats: bool = False,
        allow_bot_chats: bool = False,
        allow_group_chats: bool = False,
        allow_channel_chats: bool = False,
        allow_same_bot_chat: bool = False
    ):
        super().__init__()

        if not (allow_user_chats or allow_bot_chats or allow_group_chats or allow_channel_chats
                or allow_same_bot_chat):
            raise ValueError("Allow at least one kind of chat")

        self.query = query
        self.allow_user_chats = allow_user_chats
        self.allow_bot_chats = allow_bot_chats
        self.allow_group_chats = allow_group_chats
        self.allow_channel_chats = allow_channel_chats
        self.allow_same_bot_chat = allow_same_bot_chat

    @staticmethod
    def _parse(button_type: "raw.types.InlineButtonTypeSwitchInline") -> Optional["SwitchInlineQueryChosenChat"]:
        """Read the limits of an inline query button; None if it has none that are known."""
        kinds = {type(peer_type) for peer_type in button_type.peer_types or []}
        allowed = dict(
            allow_user_chats=raw.types.InlineQueryPeerTypePM in kinds,
            allow_bot_chats=raw.types.InlineQueryPeerTypeBotPM in kinds,
            allow_group_chats=bool(
                kinds & {raw.types.InlineQueryPeerTypeChat, raw.types.InlineQueryPeerTypeMegagroup}
            ),
            allow_channel_chats=raw.types.InlineQueryPeerTypeBroadcast in kinds,
            allow_same_bot_chat=raw.types.InlineQueryPeerTypeSameBotPM in kinds
        )

        return SwitchInlineQueryChosenChat(button_type.query, **allowed) if any(allowed.values()) else None

    def write(self) -> "raw.types.InlineButtonTypeSwitchInline":
        peer_types: List["raw.base.InlineQueryPeerType"] = []

        if self.allow_user_chats:
            peer_types.append(raw.types.InlineQueryPeerTypePM())

        if self.allow_bot_chats:
            peer_types.append(raw.types.InlineQueryPeerTypeBotPM())

        if self.allow_group_chats:
            peer_types += [raw.types.InlineQueryPeerTypeChat(), raw.types.InlineQueryPeerTypeMegagroup()]

        if self.allow_channel_chats:
            peer_types.append(raw.types.InlineQueryPeerTypeBroadcast())

        if self.allow_same_bot_chat:
            peer_types.append(raw.types.InlineQueryPeerTypeSameBotPM())

        return raw.types.InlineButtonTypeSwitchInline(query=self.query, peer_types=peer_types)
