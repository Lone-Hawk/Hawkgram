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

from typing import Optional, Union

from pyrogram import raw

from ..object import Object


class WidgetQueryWallet(Object):
    """The TON wallet of the user who sent a widget query.

    User accounts also pass it to :meth:`~pyrogram.Client.get_widget_query_answer` and
    :meth:`~pyrogram.Client.get_bot_profile_widget_query_answer`.

    Parameters:
        address (``str``):
            Address of the wallet.

        balance (``int``):
            Balance of the wallet, in nanotons.

        public_key (``bytes``, *optional*):
            Public key of the wallet, if known.

        state_init (``bytes``, *optional*):
            Serialized StateInit of the wallet contract; present if and only if *public_key* is.
    """

    def __init__(
        self,
        *,
        address: str,
        balance: int,
        public_key: Optional[bytes] = None,
        state_init: Optional[bytes] = None
    ):
        super().__init__()

        self.address = address
        self.balance = balance
        self.public_key = public_key
        self.state_init = state_init

    @staticmethod
    def _parse(
        wallet: Optional[Union["raw.types.UserWallet", "raw.types.wallet.Card"]]
    ) -> Optional["WidgetQueryWallet"]:
        if not isinstance(wallet, (raw.types.UserWallet, raw.types.wallet.Card)):
            return None

        return WidgetQueryWallet(
            address=wallet.address,
            balance=wallet.balance,
            public_key=getattr(wallet, "public_key", None) or None,
            state_init=getattr(wallet, "state_init", None) or None
        )

    def write(self) -> "raw.types.UserWallet":
        # Both are behind the same flag, so one can't be sent without the other
        if (self.public_key is None) != (self.state_init is None):
            raise ValueError("Pass both public_key and state_init, or neither")

        return raw.types.UserWallet(
            address=self.address,
            balance=self.balance,
            public_key=self.public_key,
            state_init=self.state_init
        )
