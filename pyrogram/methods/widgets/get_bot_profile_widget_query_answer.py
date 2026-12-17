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
from pyrogram import raw, utils


class GetBotProfileWidgetQueryAnswer:
    async def get_bot_profile_widget_query_answer(
        self: "pyrogram.Client",
        bot_id: Union[int, str],
        data: Union[bytes, str],
        with_wallet: bool = None
    ) -> Optional[str]:
        """Send a query to a bot from its profile widget, and get the answer.

        Telegram returns an error with code 502 if the bot doesn't answer in time.

        .. include:: /_includes/usable-by/users.rst

        Parameters:
            bot_id (``int`` | ``str``):
                Unique identifier (int) or username (str) of the bot.

            data (``bytes`` | ``str``):
                Data of the query. A string is sent encoded as UTF-8.

            with_wallet (``bool``, *optional*):
                Pass True to send your TON wallet card to the bot along with the query.

        Returns:
            ``str``: The data returned by the bot, or None if it returned none.

        Example:
            .. code-block:: python

                answer = await app.get_bot_profile_widget_query_answer("examplebot", "refresh")
        """
        r = await self.invoke(
            raw.functions.bots.GetProfileWidgetQueryAnswer(
                bot=utils.get_input_user(await self.resolve_peer(bot_id)),
                query_type=raw.types.WidgetQueryTypeData(with_wallet=with_wallet or None),
                data=data.encode() if isinstance(data, str) else data
            )
        )

        return r.result
