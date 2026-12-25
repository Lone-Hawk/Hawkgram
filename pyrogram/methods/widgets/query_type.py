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


from typing import Optional

from pyrogram import raw, types


def get_query_type(
    with_wallet: Optional[bool],
    wallet: Optional["types.WidgetQueryWallet"],
    sign_data: Optional[str],
    msg_hash: Optional[str]
) -> "raw.base.WidgetQueryType":
    """Return the raw type of a query that a user sends from a widget"""
    if sign_data is not None and msg_hash is not None:
        raise ValueError("Pass either sign_data or msg_hash, not both")

    if sign_data is None and msg_hash is None:
        if wallet is not None:
            raise ValueError("wallet needs either sign_data or msg_hash")

        return raw.types.WidgetQueryTypeData(with_wallet=with_wallet or None)

    if wallet is None:
        raise ValueError("sign_data and msg_hash need wallet")

    if with_wallet:
        raise ValueError("with_wallet can't be used together with sign_data or msg_hash")

    if sign_data is not None:
        return raw.types.WidgetQueryTypeSignData(
            wallet=wallet.write(),
            sign_data=raw.types.DataJSON(data=sign_data)
        )

    return raw.types.WidgetQueryTypeSentTransaction(wallet=wallet.write(), msg_hash=msg_hash)
