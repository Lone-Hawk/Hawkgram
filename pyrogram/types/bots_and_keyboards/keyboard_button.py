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

from pyrogram import enums, raw, types
from ..object import Object
from .button_style import read_button_style, write_button_style
from typing import Optional, Union

class KeyboardButton(Object):
    """One button of the reply keyboard.
    For simple text buttons String can be used instead of this object to specify text of the button.
    Optional fields are mutually exclusive.

    Parameters:
        text (``str``):
            Text of the button. If none of the optional fields are used, it will be sent as a message when
            the button is pressed.

        request_contact (``bool``, *optional*):
            If True, the user's phone number will be sent as a contact when the button is pressed.
            Available in private chats only.

        request_location (``bool``, *optional*):
            If True, the user's current location will be sent when the button is pressed.
            Available in private chats only.

        request_chat (:obj:`~pyrogram.types.RequestPeerTypeChannel` | :obj:`~pyrogram.types.RequestPeerTypeChat`, *optional*):
            If specified, defines the criteria used to request a suitable chats/channels.
            The identifier of the selected chats will be shared with the bot when the corresponding button is pressed.

        request_user (:obj:`~pyrogram.types.RequestPeerTypeUser`, *optional*):
            If specified, defines the criteria used to request a suitable users.
            The identifier of the selected users will be shared with the bot when the corresponding button is pressed.

        web_app (:obj:`~pyrogram.types.WebAppInfo`, *optional*):
            If specified, the described `Web App <https://core.telegram.org/bots/webapps>`_ will be launched when the
            button is pressed. The Web App will be able to send a “web_app_data” service message. Available in private
            chats only.

        request_poll (:obj:`~pyrogram.types.KeyboardButtonPollType`, *optional*):
            If specified, the user will be asked to create a poll and send it to the bot when the button is pressed.
            Available in private chats only.

        request_managed_bot (:obj:`~pyrogram.types.RequestPeerTypeManagedBot`, *optional*):
            If specified, the user will be asked to create a bot that is managed by the current bot when the button
            is pressed. Available in private chats only.

        style (:obj:`~pyrogram.enums.ButtonStyle`, *optional*):
            Style of the button.

        icon_custom_emoji_id (``str``, *optional*):
            Identifier of the custom emoji that must be shown on the button.
    """

    def __init__(
        self,
        text: str,
        request_contact: bool = None,
        request_location: bool = None,
        request_chat: Union["types.RequestPeerTypeChat","types.RequestPeerTypeChannel"] = None,
        request_user: "types.RequestPeerTypeUser" = None,
        web_app: "types.WebAppInfo" = None,
        request_poll: "types.KeyboardButtonPollType" = None,
        request_managed_bot: "types.RequestPeerTypeManagedBot" = None,
        style: "enums.ButtonStyle" = enums.ButtonStyle.DEFAULT,
        icon_custom_emoji_id: Optional[str] = None
    ):
        super().__init__()

        self.text = str(text)
        self.request_contact = request_contact
        self.request_location = request_location
        self.request_chat = request_chat
        self.request_user = request_user
        self.web_app = web_app
        self.request_poll = request_poll
        self.request_managed_bot = request_managed_bot
        self.style = style
        self.icon_custom_emoji_id = icon_custom_emoji_id

    @staticmethod
    def read(b: "raw.types.KeyboardButton") -> Union["KeyboardButton", str]:
        button_type = b.type
        style, icon_custom_emoji_id = read_button_style(b.style)
        kwargs = {}

        if isinstance(button_type, raw.types.ButtonTypeRequestPhone):
            kwargs = dict(request_contact=True)
        elif isinstance(button_type, raw.types.ButtonTypeRequestGeoLocation):
            kwargs = dict(request_location=True)
        elif isinstance(button_type, raw.types.ButtonTypeRequestPoll):
            kwargs = dict(request_poll=types.KeyboardButtonPollType.read(button_type))
        elif isinstance(button_type, raw.types.ButtonTypeSimpleWebView):
            kwargs = dict(web_app=types.WebAppInfo(url=button_type.url))
        elif isinstance(button_type, (raw.types.ButtonTypeRequestPeer, raw.types.InputButtonTypeRequestPeer)):
            kwargs = KeyboardButton._read_request(button_type)

        # Default buttons, and types of newer layers: only the text is known
        if not kwargs and style == enums.ButtonStyle.DEFAULT and icon_custom_emoji_id is None:
            return b.text

        return KeyboardButton(text=b.text, style=style, icon_custom_emoji_id=icon_custom_emoji_id, **kwargs)

    @staticmethod
    def _read_request(
        button_type: Union["raw.types.ButtonTypeRequestPeer", "raw.types.InputButtonTypeRequestPeer"]
    ) -> dict:
        peer_type = button_type.peer_type

        if isinstance(peer_type, raw.types.RequestPeerTypeCreateBot):
            return dict(
                request_managed_bot=types.RequestPeerTypeManagedBot(
                    button_id=button_type.button_id,
                    suggested_name=peer_type.suggested_name,
                    suggested_username=peer_type.suggested_username,
                    is_managed=bool(peer_type.bot_managed)
                )
            )

        kwargs = dict(button_id=button_type.button_id, max=button_type.max_quantity)

        # Only known for buttons that were not sent yet
        if isinstance(button_type, raw.types.InputButtonTypeRequestPeer):
            kwargs.update(
                is_name_requested=bool(button_type.name_requested),
                is_username_requested=bool(button_type.username_requested),
                is_photo_requested=bool(button_type.photo_requested)
            )

        if isinstance(peer_type, raw.types.RequestPeerTypeUser):
            return dict(
                request_user=types.RequestPeerTypeUser(
                    is_bot=peer_type.bot,
                    is_premium=peer_type.premium,
                    **kwargs
                )
            )

        if isinstance(peer_type, (raw.types.RequestPeerTypeChat, raw.types.RequestPeerTypeBroadcast)):
            kwargs.update(
                is_creator=peer_type.creator,
                is_username=peer_type.has_username,
                user_privileges=KeyboardButton._read_privileges(peer_type.user_admin_rights),
                bot_privileges=KeyboardButton._read_privileges(peer_type.bot_admin_rights)
            )

            if isinstance(peer_type, raw.types.RequestPeerTypeBroadcast):
                return dict(request_chat=types.RequestPeerTypeChannel(**kwargs))

            return dict(
                request_chat=types.RequestPeerTypeChat(
                    is_bot_participant=peer_type.bot_participant,
                    is_forum=peer_type.forum,
                    **kwargs
                )
            )

        return {}

    @staticmethod
    def _read_privileges(
        admin_rights: Optional["raw.types.ChatAdminRights"]
    ) -> Optional["types.ChatPrivileges"]:
        return types.ChatPrivileges._parse(admin_rights) if admin_rights is not None else None

    @staticmethod
    def _write_privileges(
        privileges: Optional["types.ChatPrivileges"]
    ) -> Optional["raw.types.ChatAdminRights"]:
        if privileges is None:
            return None

        return raw.types.ChatAdminRights(
            change_info=privileges.can_change_info,
            post_messages=privileges.can_post_messages,
            edit_messages=privileges.can_edit_messages,
            delete_messages=privileges.can_delete_messages,
            ban_users=privileges.can_restrict_members,
            invite_users=privileges.can_invite_users,
            pin_messages=privileges.can_pin_messages,
            add_admins=privileges.can_promote_members,
            anonymous=privileges.is_anonymous,
            manage_call=privileges.can_manage_video_chats,
            other=privileges.can_manage_chat,
            manage_topics=privileges.can_manage_topics,
            post_stories=privileges.can_post_stories,
            edit_stories=privileges.can_edit_stories,
            delete_stories=privileges.can_delete_stories,
            manage_direct_messages=privileges.can_manage_direct_messages
        )

    def _write_type(self) -> "raw.base.ButtonType":
        if self.request_contact:
            return raw.types.ButtonTypeRequestPhone()

        if self.request_location:
            return raw.types.ButtonTypeRequestGeoLocation()

        if self.request_chat:
            request = self.request_chat
            peer_type = dict(
                creator=request.is_creator,
                has_username=request.is_username,
                user_admin_rights=self._write_privileges(request.user_privileges),
                bot_admin_rights=self._write_privileges(request.bot_privileges)
            )

            if isinstance(request, types.RequestPeerTypeChannel):
                peer_type = raw.types.RequestPeerTypeBroadcast(**peer_type)
            else:
                peer_type = raw.types.RequestPeerTypeChat(
                    bot_participant=request.is_bot_participant,
                    forum=request.is_forum,
                    **peer_type
                )
        elif self.request_user:
            request = self.request_user
            peer_type = raw.types.RequestPeerTypeUser(
                bot=request.is_bot,
                premium=request.is_premium
            )
        elif self.web_app:
            return raw.types.ButtonTypeSimpleWebView(url=self.web_app.url)
        elif self.request_poll:
            return self.request_poll.write()
        elif self.request_managed_bot:
            return raw.types.InputButtonTypeRequestPeer(
                button_id=self.request_managed_bot.button_id,
                peer_type=raw.types.RequestPeerTypeCreateBot(
                    bot_managed=self.request_managed_bot.is_managed or None,
                    suggested_name=self.request_managed_bot.suggested_name,
                    suggested_username=self.request_managed_bot.suggested_username
                ),
                max_quantity=1
            )
        else:
            return raw.types.ButtonTypeDefault()

        return raw.types.InputButtonTypeRequestPeer(
            button_id=request.button_id,
            peer_type=peer_type,
            max_quantity=request.max,
            name_requested=request.is_name_requested,
            username_requested=request.is_username_requested,
            photo_requested=request.is_photo_requested
        )

    def write(self) -> "raw.types.KeyboardButton":
        return raw.types.KeyboardButton(
            text=self.text,
            type=self._write_type(),
            style=write_button_style(self.style, self.icon_custom_emoji_id)
        )
