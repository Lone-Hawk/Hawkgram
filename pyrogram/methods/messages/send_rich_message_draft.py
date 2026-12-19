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
from pyrogram import raw, types


class SendRichMessageDraft:
    async def send_rich_message_draft(
        self: "pyrogram.Client",
        chat_id: Union[int, str],
        draft_id: int,
        html: Optional[str] = None,
        markdown: Optional[str] = None,
        rich_message: Optional[Union["types.RichMessage", "types.InputRichMessage"]] = None,
        blocks: Optional[List["types.RichBlock"]] = None,
        is_rtl: Optional[bool] = None,
        disable_auto_links: Optional[bool] = None,
        message_thread_id: Optional[int] = None,
        can_stop: Optional[bool] = None,
        keep_on_stop: Optional[bool] = None
    ) -> bool:
        """Show a user a rich message while it is still being written, for example by an AI.

        The draft is a preview that disappears after about 30 seconds. Call this method again with the same *draft_id*
        to update it, and send the finished message with :meth:`~pyrogram.Client.send_rich_message`.

        Pass exactly one of *html*, *markdown*, *blocks* or *rich_message*. Telegram doesn't take new files in drafts:
        use the file_id of files that are already on the Telegram servers.

        .. include:: /_includes/usable-by/bots.rst

        Parameters:
            chat_id (``int`` | ``str``):
                Unique identifier (int) or username (str) of the private chat.

            draft_id (``int``):
                Identifier of the draft, any number but 0. Changes to a draft with the same identifier are animated.

            html (``str``, *optional*):
                HTML-formatted text of the message.

            markdown (``str``, *optional*):
                Markdown-formatted text of the message.

            rich_message (:obj:`~pyrogram.types.InputRichMessage` | :obj:`~pyrogram.types.RichMessage`, *optional*):
                The rich message to show.

            blocks (List of :obj:`~pyrogram.types.RichBlock`, *optional*):
                Blocks of the message.

            is_rtl (``bool``, *optional*):
                Pass True to show the message from right to left.

            disable_auto_links (``bool``, *optional*):
                Pass True to disable automatic detection of links, email addresses and similar entities.

            message_thread_id (``int``, *optional*):
                Unique identifier of the topic the draft is shown in.

            can_stop (``bool``, *optional*):
                Pass True to show a button that asks the bot to stop. When it is pressed, the bot gets a raw
                :obj:`~pyrogram.raw.types.SendMessageStopDraftAction` with the *draft_id* as ``random_id`` (see
                :meth:`~pyrogram.Client.on_raw_update`).

            keep_on_stop (``bool``, *optional*):
                Pass True to keep showing the draft when the button is pressed, until it disappears by itself or the
                bot sends a message.

        Returns:
            ``bool``: On success, True is returned.

        Example:
            .. code-block:: python

                from pyrogram.types import RichThinking

                await app.send_rich_message_draft(chat_id, 1, blocks=[RichThinking("Thinking...")])
                await app.send_rich_message_draft(chat_id, 1, markdown="# Answer\\n\\nThe first part")
                await app.send_rich_message(chat_id, markdown="# Answer\\n\\nThe first part and the rest")
        """
        if not draft_id:
            raise ValueError("draft_id can't be 0")

        peer = await self.resolve_peer(chat_id)

        return await self.invoke(
            raw.functions.messages.SetTyping(
                peer=peer,
                top_msg_id=message_thread_id,
                action=raw.types.InputSendMessageRichMessageDraftAction(
                    random_id=draft_id,
                    rich_message=await types.RichMessage._build_input(
                        self,
                        html=html,
                        markdown=markdown,
                        rich_message=rich_message,
                        blocks=blocks,
                        is_rtl=is_rtl,
                        disable_auto_links=disable_auto_links,
                        peer=peer
                    ),
                    can_stop=can_stop or None,
                    keep_on_stop=keep_on_stop or None
                )
            )
        )
