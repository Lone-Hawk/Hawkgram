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

import pyrogram
from pyrogram import raw, types

from .query_type import get_query_type


class GetWidgetQueryAnswer:
    async def get_widget_query_answer(
        self: "pyrogram.Client",
        chat_id: Union[int, str],
        message_id: int,
        data: Union[bytes, str],
        with_wallet: bool = None,
        wallet: "types.WidgetQueryWallet" = None,
        sign_data: str = None,
        msg_hash: str = None
    ) -> Optional[str]:
        """Send a query to the bot from a widget in a message, and get the answer.

        Telegram returns an error with code 502 if the bot doesn't answer in time.

        .. include:: /_includes/usable-by/users.rst

        Parameters:
            chat_id (``int`` | ``str``):
                Unique identifier (int) or username (str) of the target chat.
                For your personal cloud (Saved Messages) you can simply use "me" or "self".
                For a contact that exists in your Telegram address book you can use his phone number (str).
                You can also use chat public link in form of *t.me/<username>* (str).

            message_id (``int``):
                Identifier of the message with the widget.

            data (``bytes`` | ``str``):
                Data of the query. A string is sent encoded as UTF-8.

            with_wallet (``bool``, *optional*):
                Pass True to send your TON wallet card to the bot along with the query.

            wallet (:obj:`~pyrogram.types.WidgetQueryWallet`, *optional*):
                Your TON wallet, needed with *sign_data* and *msg_hash*.

            sign_data (``str``, *optional*):
                JSON-serialized data that you signed with your wallet, to send it to the bot.
                Hawkgram doesn't sign anything itself.

            msg_hash (``str``, *optional*):
                The msg_hash of a transaction that you sent from your wallet, to tell the bot about it.
                Hawkgram doesn't send the transaction itself.

        Returns:
            ``str``: The data returned by the bot, or None if it returned none.

        Raises:
            ValueError: In case *wallet*, *sign_data*, *msg_hash* and *with_wallet* don't fit together.

        Example:
            .. code-block:: python

                answer = await app.get_widget_query_answer(chat_id, message_id, "click")
        """
        r = await self.invoke(
            raw.functions.messages.GetBotWidgetQueryAnswer(
                peer=await self.resolve_peer(chat_id),
                msg_id=message_id,
                query_type=get_query_type(with_wallet, wallet, sign_data, msg_hash),
                data=data.encode() if isinstance(data, str) else data
            )
        )

        return r.result
