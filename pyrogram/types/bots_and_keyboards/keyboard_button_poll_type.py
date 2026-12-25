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

from pyrogram import enums, raw

from ..object import Object


class KeyboardButtonPollType(Object):
    """The kind of poll a user can create and send when a :obj:`~pyrogram.types.KeyboardButton` is pressed.

    Parameters:
        type (:obj:`~pyrogram.enums.PollType`, *optional*):
            Pass :obj:`~pyrogram.enums.PollType.QUIZ` to only allow quizzes, or
            :obj:`~pyrogram.enums.PollType.REGULAR` to only allow regular polls.
            By default, the user can create a poll of any type.
    """

    def __init__(self, type: Optional["enums.PollType"] = None):
        super().__init__()

        self.type = type

    @staticmethod
    def read(b: "raw.types.ButtonTypeRequestPoll") -> "KeyboardButtonPollType":
        if b.quiz is None:
            return KeyboardButtonPollType()

        return KeyboardButtonPollType(enums.PollType.QUIZ if b.quiz else enums.PollType.REGULAR)

    def write(self) -> "raw.types.ButtonTypeRequestPoll":
        return raw.types.ButtonTypeRequestPoll(
            quiz=None if self.type is None else self.type == enums.PollType.QUIZ
        )
