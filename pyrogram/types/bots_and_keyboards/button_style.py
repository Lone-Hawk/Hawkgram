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

"""Reading and writing the look of keyboard buttons, shared by all kinds of them."""

from typing import Optional, Tuple

from pyrogram import enums, raw


def read_button_style(
    style: Optional["raw.types.KeyboardButtonStyle"]
) -> Tuple["enums.ButtonStyle", Optional[str]]:
    """Get the style and the custom emoji identifier of a received button."""
    if style is None:
        return enums.ButtonStyle.DEFAULT, None

    if style.bg_primary:
        button_style = enums.ButtonStyle.PRIMARY
    elif style.bg_danger:
        button_style = enums.ButtonStyle.DANGER
    elif style.bg_success:
        button_style = enums.ButtonStyle.SUCCESS
    else:
        button_style = enums.ButtonStyle.DEFAULT

    return button_style, str(style.icon) if style.icon else None


def write_button_style(
    style: "enums.ButtonStyle",
    icon_custom_emoji_id: Optional[str]
) -> Optional["raw.types.KeyboardButtonStyle"]:
    if style == enums.ButtonStyle.DEFAULT and icon_custom_emoji_id is None:
        return None

    return raw.types.KeyboardButtonStyle(
        bg_primary=style == enums.ButtonStyle.PRIMARY,
        bg_danger=style == enums.ButtonStyle.DANGER,
        bg_success=style == enums.ButtonStyle.SUCCESS,
        icon=int(icon_custom_emoji_id) if icon_custom_emoji_id is not None else None
    )
