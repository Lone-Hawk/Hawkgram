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

from typing import Union

import pyrogram
from pyrogram import raw


class AnswerWidgetQuery:
    async def answer_widget_query(
        self: "pyrogram.Client",
        query_id: Union[int, str],
        data: str = None
    ) -> bool:
        """Answer a query sent to the bot by one of its widgets.

        See :obj:`~pyrogram.types.WidgetQuery` and :meth:`~pyrogram.Client.on_widget_query`.

        .. include:: /_includes/usable-by/bots.rst

        Parameters:
            query_id (``int`` | ``str``):
                Identifier of the widget query.

            data (``str``, *optional*):
                Data to return to the widget.

        Returns:
            ``bool``: True on success.

        Example:
            .. code-block:: python

                @app.on_widget_query()
                async def on_query(client, query):
                    await client.answer_widget_query(query.id, '{"ok": true}')
        """
        return await self.invoke(
            raw.functions.messages.SetBotWidgetQueryAnswer(
                query_id=int(query_id),
                result=data
            )
        )
