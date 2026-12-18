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

from typing import List, Optional, Union

import pyrogram
from pyrogram import enums, raw

from .rich_block import RichBlock, write_caption


class RichMap(RichBlock):
    """A map in a rich message.

    Parameters:
        latitude (``float``):
            Latitude of the center of the map.

        longitude (``float``):
            Longitude of the center of the map.

        zoom (``int``, *optional*):
            Zoom level, up to 24. By default Telegram chooses it.

        width (``int``, *optional*):
            Width of the map. Width and height together can be at most 10000, and neither can be more than 20 times
            the other. By default Telegram chooses them.

        height (``int``, *optional*):
            Height of the map.

        caption (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Caption shown under the map.

        credit (``str`` | :obj:`~pyrogram.raw.base.RichText`, *optional*):
            Who or what the map is from, shown with the caption.
    """

    def __init__(
        self,
        latitude: float,
        longitude: float,
        zoom: int = 0,
        width: int = 0,
        height: int = 0,
        caption: Union[str, "raw.base.RichText"] = None,
        credit: Union[str, "raw.base.RichText"] = None
    ):
        super().__init__()

        self.latitude = latitude
        self.longitude = longitude
        self.zoom = zoom
        self.width = width
        self.height = height
        self.caption = caption
        self.credit = credit

    async def write(
        self,
        client: "pyrogram.Client",
        parse_mode: Optional["enums.ParseMode"] = None,
        files: List[Union["raw.base.InputPhoto", "raw.base.InputDocument"]] = None
    ) -> "raw.base.PageBlock":
        return raw.types.InputPageBlockMap(
            geo=raw.types.InputGeoPoint(lat=self.latitude, long=self.longitude),
            zoom=self.zoom,
            w=self.width,
            h=self.height,
            caption=await write_caption(client, self.caption, self.credit, parse_mode)
        )
