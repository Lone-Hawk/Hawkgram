HTML Widgets
============

Bots can send small HTML apps, called widgets, as messages, and show one instead of their profile. A widget can send
queries to the bot, which answers them, and the bot can change the data the widget shows at any time.

.. contents:: Contents
    :backlinks: none
    :depth: 1
    :local:

-----

Sending a widget
----------------

:meth:`~pyrogram.Client.send_widget` sends the HTML code of a widget (up to 32 KB, at most 4 KB once compressed):

.. code-block:: python

    html = "<h3>Weather</h3><p id='temp'>Loading...</p>"

    message = await app.send_widget(
        chat_id, html,
        height=80,                      # 0 (the default) lets the widget choose its height
        public_data='{"temp": 21}',     # kept in copies and forwards of the message
        chat_data='{"city": "Paris"}',  # specific to this chat
        allow_queries=True              # let the widget send queries to the bot
    )

A widget can also have a caption, shown above it with ``show_caption_above_media=True``. Inline bots send widgets as
results with :obj:`~pyrogram.types.InputWidgetMessageContent`.

.. note::

    Telegram hasn't published how the HTML of a widget sends queries or reads its data, so this guide only covers the
    bot's side.

To turn a message the bot already sent into a widget, pass :obj:`~pyrogram.types.InputMediaWidget` to
:meth:`~pyrogram.Client.edit_message_media`, or to :meth:`~pyrogram.Client.edit_inline_media` for inline messages:

.. code-block:: python

    from pyrogram.types import InputMediaWidget

    await app.edit_message_media(chat_id, message_id, InputMediaWidget(html, height=80))

Shared widgets
^^^^^^^^^^^^^^

Pass ``is_shared=True`` to create a shared widget. Its identifier is in
:attr:`Message.widget.widget_id <pyrogram.types.Widget.widget_id>`; send it to more chats with ``widget_id`` instead
of the HTML, and change the public data of every copy at once with :meth:`~pyrogram.Client.edit_widget_data`:

.. code-block:: python

    shared = await app.send_widget(chat_id, html, is_shared=True)
    await app.send_widget(other_chat_id, widget_id=shared.widget.widget_id)

    await app.edit_widget_data(shared.widget.widget_id, '{"temp": 23}', cache_time=60)

Changing the data
-----------------

- :meth:`~pyrogram.Client.edit_message_widget_data` changes the public data, the chat data or both of a widget in a
  message sent by the bot.
- :meth:`~pyrogram.Client.edit_inline_widget_data` does the same for a widget in an inline message.
- :meth:`~pyrogram.Client.edit_widget_data` changes the public data of a shared widget everywhere it was sent.

Answering queries
-----------------

Queries from widgets arrive in :meth:`~pyrogram.Client.on_widget_query` as :obj:`~pyrogram.types.WidgetQuery`
objects. Answer each one with :meth:`WidgetQuery.answer() <pyrogram.types.WidgetQuery.answer>` or
:meth:`~pyrogram.Client.answer_widget_query`:

.. code-block:: python

    from pyrogram import enums

    @app.on_widget_query()
    async def on_query(client, query):
        if query.type == enums.WidgetQueryType.DATA and query.data == b"refresh":
            await query.answer('{"temp": 22}')

``query.source`` (:obj:`~pyrogram.enums.WidgetQuerySource`) tells where the query came from: a message, an inline
message, a copy of a shared widget or the profile widget. Queries can also carry data signed by the user's TON wallet
(``SIGN_DATA``) or tell the bot about a transaction the user sent (``SENT_TRANSACTION``); ``query.wallet`` then holds
the wallet, and ``query.wallet_card`` holds the wallet card the user chose to share, if any.

The profile widget
------------------

A bot's profile widget is set up outside the API. The bot fills in its data:

.. code-block:: python

    await app.edit_bot_profile_widget_data('{"online": 128}')           # for everyone
    await app.edit_bot_profile_widget_chat_data(user_id, '{"score": 7}')  # for one user

Users see it in :attr:`Chat.bot_profile_widget <pyrogram.types.Chat.bot_profile_widget>`, returned by
:meth:`~pyrogram.Client.get_chat` for the bot.

From a user account
-------------------

Received widgets are in :attr:`Message.widget <pyrogram.types.Message.widget>`, with the media type
:obj:`~pyrogram.enums.MessageMediaType.WIDGET`. A user account can query a widget and read its public data:

.. code-block:: python

    answer = await app.get_widget_query_answer(chat_id, message_id, "refresh")
    public = await app.get_widget_public_data(chat_id, message_id)
    print(public.data, public.poll_period)

:meth:`~pyrogram.Client.get_bot_profile_widget_query_answer` and
:meth:`~pyrogram.Client.get_bot_profile_widget_public_data` do the same for a bot's profile widget.

Both query methods can also send the bot data you signed with your TON wallet (``wallet`` and ``sign_data``), or tell
it about a transaction you sent (``wallet`` and ``msg_hash``). Hawkgram only passes these on: it doesn't sign data or
send transactions.

:meth:`~pyrogram.Client.on_widget_data_updated` tells you when the data of a widget changes, in a message or in a
bot's profile, as a :obj:`~pyrogram.types.WidgetDataUpdated` object:

.. code-block:: python

    @app.on_widget_data_updated()
    async def on_change(client, update):
        if update.message_id:
            print(update.chat.id, update.message_id, update.public_data, update.chat_data)
        elif update.is_removed:
            print(update.bot_id, "has no profile widget any more")
        else:
            print(update.bot_id, update.chat_data)
