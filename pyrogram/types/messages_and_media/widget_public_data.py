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

from pyrogram import raw

from ..object import Object


class WidgetPublicData(Object):
    """The current public data of a widget.

    Parameters:
        data (``str``, *optional*):
            Public data of the widget. None if it didn't change since the hash passed in the request.

        poll_period (``int``):
            Number of seconds after which the public data can be requested again.

        hash (``int``, *optional*):
            Hash of the data. Pass it to the next request to receive the data only when it changed.
    """

    def __init__(
        self,
        *,
        data: Optional[str] = None,
        poll_period: int,
        hash: Optional[int] = None
    ):
        super().__init__()

        self.data = data
        self.poll_period = poll_period
        self.hash = hash

    @staticmethod
    def _parse(result: "raw.base.messages.WidgetPublicData") -> "WidgetPublicData":
        if isinstance(result, raw.types.messages.WidgetPublicData):
            return WidgetPublicData(data=result.data, poll_period=result.period, hash=result.hash)

        return WidgetPublicData(poll_period=getattr(result, "period", 0))
