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

from .answer_widget_query import AnswerWidgetQuery
from .edit_bot_profile_widget_chat_data import EditBotProfileWidgetChatData
from .edit_bot_profile_widget_data import EditBotProfileWidgetData
from .edit_inline_widget_data import EditInlineWidgetData
from .edit_message_widget_data import EditMessageWidgetData
from .edit_widget_data import EditWidgetData
from .get_bot_profile_widget_public_data import GetBotProfileWidgetPublicData
from .get_bot_profile_widget_query_answer import GetBotProfileWidgetQueryAnswer
from .get_widget_public_data import GetWidgetPublicData
from .get_widget_query_answer import GetWidgetQueryAnswer
from .send_widget import SendWidget


class Widgets(
    AnswerWidgetQuery,
    EditBotProfileWidgetChatData,
    EditBotProfileWidgetData,
    EditInlineWidgetData,
    EditMessageWidgetData,
    EditWidgetData,
    GetBotProfileWidgetPublicData,
    GetBotProfileWidgetQueryAnswer,
    GetWidgetPublicData,
    GetWidgetQueryAnswer,
    SendWidget,
):
    pass
