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

import pyrogram
from pyrogram import raw


class EditWidgetData:
    async def edit_widget_data(
        self: "pyrogram.Client",
        widget_id: int,
        public_data: str,
        cache_time: int = None
    ) -> bool:
        """Change the public data of a shared widget, in every message it was sent to.

        .. include:: /_includes/usable-by/bots.rst

        Parameters:
            widget_id (``int``):
                Identifier of the shared widget, from :obj:`~pyrogram.types.Widget`.

            public_data (``str``):
                New public data of the widget.

            cache_time (``int``, *optional*):
                Time during which the public data can be cached, in seconds; 5-3600.
                Defaults to the current value, which is 30 at first.

        Returns:
            ``bool``: True on success.

        Example:
            .. code-block:: python

                await app.edit_widget_data(widget_id, '{"price": 3.5}', cache_time=60)
        """
        return await self.invoke(
            raw.functions.messages.EditWidgetData(
                widget_id=widget_id,
                public_data=public_data,
                cache_time=cache_time or None
            )
        )
