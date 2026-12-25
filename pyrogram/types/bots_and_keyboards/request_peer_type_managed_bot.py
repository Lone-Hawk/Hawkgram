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

from ..object import Object


class RequestPeerTypeManagedBot(Object):
    """Object used to request clients to create a bot that is managed by the current bot.

    When the user creates the bot, the current bot receives a service message with
    :obj:`~pyrogram.types.ManagedBotCreated`. The current bot must be able to manage bots.

    Parameters:
        button_id (``int``, *optional*):
            Button identifier.

        suggested_name (``str``, *optional*):
            Name suggested for the new bot.

        suggested_username (``str``, *optional*):
            Username suggested for the new bot; must end with "bot".

        is_managed (``bool``, *optional*):
            Pass False if the new bot shouldn't be managed by the current bot.
            default True.
    """

    def __init__(
        self,
        button_id: int = 0,
        suggested_name: str = None,
        suggested_username: str = None,
        is_managed: bool = True
    ):
        super().__init__()

        self.button_id = button_id
        self.suggested_name = suggested_name
        self.suggested_username = suggested_username
        self.is_managed = is_managed
