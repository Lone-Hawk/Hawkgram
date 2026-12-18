Rich Messages
=============

Rich messages go beyond formatted text: they hold headings, paragraphs, lists, tables, quotes, formulas, collapsible
sections and rows of buttons placed between the text. Telegram apps that can't show them yet show nothing for the
rich part, so pair them with a plain text where that matters (see `Ephemeral rich messages`_).

.. contents:: Contents
    :backlinks: none
    :depth: 1
    :local:

-----

From HTML or Markdown
---------------------

The quickest way is to write the whole message in Telegram's rich message HTML or Markdown and let Telegram build it:

.. code-block:: python

    await app.send_rich_message("me", html="<h1>Release notes</h1><ul><li>Faster</li><li>Smaller</li></ul>")

    await app.send_rich_message("me", markdown="# Release notes\n\n- Faster\n- Smaller")

From blocks
-----------

For collapsible sections, buttons inside the message or footers, build the message block by block with the
``Rich*`` types and pass them as ``blocks``:

.. code-block:: python

    from pyrogram.enums import ButtonStyle
    from pyrogram.types import (
        RichHeading, RichParagraph, RichDetails, RichQuote, RichList,
        RichButtonRow, RichButton, RichFooter
    )

    await app.send_rich_message(chat_id, blocks=[
        RichHeading("Welcome, Ana!"),
        RichParagraph("Type a **movie name** to search."),
        RichDetails("How to search", [
            RichParagraph("Send the title, with the year if you know it:"),
            RichQuote("Example: `Avatar 2009`")
        ], is_open=True),
        RichList(["Movies", "Series", "Anime"]),
        RichButtonRow([
            RichButton("Updates", url="https://t.me/example", style=ButtonStyle.PRIMARY),
            RichButton("Help", callback_data="help")
        ]),
        RichFooter("__Enjoy!__")
    ])

The available blocks:

- :obj:`~pyrogram.types.RichHeading`: a heading, ``size`` 1 (the largest) to 6.
- :obj:`~pyrogram.types.RichParagraph`: a paragraph.
- :obj:`~pyrogram.types.RichFooter`: small text, usually at the end.
- :obj:`~pyrogram.types.RichDivider`: a horizontal line.
- :obj:`~pyrogram.types.RichQuote`: a quote of one text or of other blocks, with an optional credit; it can start
  collapsed.
- :obj:`~pyrogram.types.RichDetails`: a title that opens to show its blocks when tapped.
- :obj:`~pyrogram.types.RichList`: a bulleted or numbered list; an item is a text or a list of blocks.
- :obj:`~pyrogram.types.RichCode`: preformatted text such as code, never parsed for formatting.
- :obj:`~pyrogram.types.RichMath`: a formula in LaTeX.
- :obj:`~pyrogram.types.RichPhoto`: a photo with an optional caption and credit (see `Photos and videos`_).
- :obj:`~pyrogram.types.RichVideo`: a video with an optional caption and credit.
- :obj:`~pyrogram.types.RichButtonRow`: a row of :obj:`~pyrogram.types.RichButton`.

Blocks with no type of their own yet, such as tables, can be passed as raw :obj:`~pyrogram.raw.base.PageBlock` objects
in the same list. Raw blocks for audios and other files don't work this way, because the file itself has to be sent along
with them.

.. note::

    Telegram refuses some page blocks in rich messages, for example the article title and header blocks used by
    Instant View pages (``RICH_MESSAGE_BLOCK_UNSUPPORTED``): use :obj:`~pyrogram.types.RichHeading` for headings.
    Telegram also limits the total text length, the number of blocks and how deeply blocks can be nested.

Formatting in blocks
^^^^^^^^^^^^^^^^^^^^

Texts in blocks are formatted like message texts (see :doc:`text-formatting`): Markdown and HTML together by default.
To choose another parse mode, or to set the message direction, wrap the blocks in an
:obj:`~pyrogram.types.InputRichMessage` and pass it as ``rich_message``:

.. code-block:: python

    from pyrogram.enums import ParseMode
    from pyrogram.types import InputRichMessage, RichParagraph

    await app.send_rich_message(chat_id, rich_message=InputRichMessage(
        blocks=[RichParagraph("<b>Bold</b> and **not bold**")],
        parse_mode=ParseMode.HTML
    ))

A raw :obj:`~pyrogram.raw.base.RichText` can be passed instead of a string, for rich texts that formatting can't
express.

Photos and videos
^^^^^^^^^^^^^^^^^

:obj:`~pyrogram.types.RichPhoto` and :obj:`~pyrogram.types.RichVideo` take the same kinds of file as
:meth:`~pyrogram.Client.send_photo` and :meth:`~pyrogram.Client.send_video`: the path of a local file, an HTTP URL, a
file_id or a file-like object. New files are uploaded when the message is sent. Both can be used inside other blocks
too:

.. code-block:: python

    from pyrogram.types import RichDetails, RichHeading, RichPhoto, RichVideo

    await app.send_rich_message(chat_id, blocks=[
        RichHeading("Avatar"),
        RichPhoto("poster.jpg", caption="The **poster**", credit="20th Century Studios"),
        RichVideo("trailer.mp4", caption="Trailer", duration=150, width=1920, height=1080),
        RichDetails("Spoilers", [RichPhoto("https://example.com/ending.jpg", has_spoiler=True)])
    ])

To send the same photo or video many times, pass its file_id, so it isn't uploaded again for each message. Telegram
allows up to 50 media files in one message.

In ``html`` and ``markdown``, Telegram gets photos and videos from their URL:
``<img src="https://example.com/photo.jpg"/>``, ``<video src="https://example.com/video.mp4"/>`` or
``![](https://example.com/photo.jpg "Caption")``.

Buttons
^^^^^^^

A :obj:`~pyrogram.types.RichButton` does exactly one thing: open a ``url``, send ``callback_data`` to the bot (handled
by :meth:`~pyrogram.Client.on_callback_query`), open a ``web_app_url``, copy ``copy_text`` to the clipboard or open
the profile of ``user_id``. Its ``style`` is one of :obj:`~pyrogram.enums.ButtonStyle`: ``PRIMARY``, ``DANGER``,
``SUCCESS``, ``LINK`` (shown as a link) or the default.

The buttons of a :obj:`~pyrogram.types.RichButtonRow` stretch over the whole width, sharing it evenly. Pass an
``alignment`` (:obj:`~pyrogram.enums.RichBlockAlignment`) to keep them compact on the left, in the center or on the
right.

Ephemeral rich messages
-----------------------

:meth:`~pyrogram.Client.send_ephemeral_message` sends a message that only one user of a chat sees. Give it a
``rich_message`` and, ideally, a ``text`` too: apps that can't show rich messages show the text instead.

.. code-block:: python

    from pyrogram.types import InputRichMessage, RichHeading, RichParagraph

    await app.send_ephemeral_message(
        chat_id, user_id,
        "Welcome! Type a movie name to search.",
        rich_message=InputRichMessage(blocks=[
            RichHeading("Welcome!"),
            RichParagraph("Type a **movie name** to search.")
        ])
    )

:meth:`~pyrogram.Client.edit_ephemeral_message` takes a ``rich_message`` the same way.

Editing and inline results
--------------------------

:meth:`~pyrogram.Client.edit_rich_message` takes the same ``html``, ``markdown``, ``blocks`` and ``rich_message``
arguments as :meth:`~pyrogram.Client.send_rich_message`. To send a rich message as the result of an inline query,
use :obj:`~pyrogram.types.InputRichMessageContent` with the same arguments.

Received rich messages
----------------------

A received rich message is in :attr:`Message.rich_message <pyrogram.types.Message.rich_message>`, a
:obj:`~pyrogram.types.RichMessage`. Its ``text`` property gives the whole message as plain text, and ``blocks``
holds the raw page blocks. If ``is_partial`` is True, get the full message with
:meth:`~pyrogram.Client.get_rich_message`.

A received rich message can be sent again as it is, for example after
:meth:`~pyrogram.Client.translate_rich_message`:

.. code-block:: python

    translated = await app.translate_rich_message("en", chat_id=chat_id, message_id=message_id)
    await app.send_rich_message("me", rich_message=translated)
