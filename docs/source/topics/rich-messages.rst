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
- :obj:`~pyrogram.types.RichPullQuote`: a quote with centered text that stands out.
- :obj:`~pyrogram.types.RichList`: a bulleted or numbered list, also with checkboxes (see `Lists`_).
- :obj:`~pyrogram.types.RichTable`: a table (see `Tables`_).
- :obj:`~pyrogram.types.RichCode`: preformatted text such as code, never parsed for formatting.
- :obj:`~pyrogram.types.RichMath`: a formula in LaTeX.
- :obj:`~pyrogram.types.RichPhoto`: a photo with an optional caption and credit (see `Photos, videos and other files`_).
- :obj:`~pyrogram.types.RichVideo`: a video.
- :obj:`~pyrogram.types.RichAnimation`: a GIF or a video without sound; it plays by itself and repeats.
- :obj:`~pyrogram.types.RichAudio`: an audio file, shown as music.
- :obj:`~pyrogram.types.RichVoice`: a voice message.
- :obj:`~pyrogram.types.RichDocument`: a file of any kind.
- :obj:`~pyrogram.types.RichCollage` and :obj:`~pyrogram.types.RichSlideshow`: several photos and videos, shown
  together or one at a time.
- :obj:`~pyrogram.types.RichMap`: a map.
- :obj:`~pyrogram.types.RichAnchor`: an invisible mark to link to (see `Links inside a message`_).
- :obj:`~pyrogram.types.RichThinking`: a "Thinking..." placeholder, for drafts only (see `Drafts`_).
- :obj:`~pyrogram.types.RichButtonRow`: a row of :obj:`~pyrogram.types.RichButton`.

Raw :obj:`~pyrogram.raw.base.PageBlock` objects can be passed in the same list. Raw blocks that show a file don't work
this way, because the file itself has to be sent along with them.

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

For what Markdown and HTML can't express, pass a list of pieces instead of a string. Besides strings, a piece can be a
:obj:`~pyrogram.types.RichText` (subscript, superscript or highlighted), a :obj:`~pyrogram.types.RichMath`, a
:obj:`~pyrogram.types.RichDate` (shown in the reader's language and time zone) or a :obj:`~pyrogram.types.RichButton`:

.. code-block:: python

    from pyrogram.enums import RichTextStyle
    from pyrogram.types import RichButton, RichDate, RichMath, RichParagraph, RichText

    RichParagraph(["H", RichText("2", RichTextStyle.SUBSCRIPT), "O is **water**, and ", RichMath("e = mc^2")])
    RichParagraph(["The next episode is out ", RichDate("on Friday at 20:00", release_date, "wDt")])
    RichParagraph(["Not what you wanted? ", RichButton("Search again", callback_data="again")])

Turn formatting off for a text written by someone else, such as a user's name, so that marks in it don't format your
message:

.. code-block:: python

    from pyrogram.enums import ParseMode
    from pyrogram.types import RichHeading, RichText

    RichHeading(["Welcome, ", RichText(user.first_name, parse_mode=ParseMode.DISABLED)])

A raw :obj:`~pyrogram.raw.base.RichText` works as well, alone or as a piece.

Links inside a message
^^^^^^^^^^^^^^^^^^^^^^

Put a :obj:`~pyrogram.types.RichAnchor` before a block and link to it with ``[text](#name)``. For a footnote, name the
text itself:

.. code-block:: python

    blocks=[
        RichParagraph("See the [rules](#rules). Some say otherwise [1](#note-1)."),
        RichAnchor("rules"),
        RichHeading("Rules"),
        RichParagraph(RichText("1. Not everyone agrees.", anchor="note-1"))
    ]

Lists
^^^^^

An item of a :obj:`~pyrogram.types.RichList` is a text, a list of blocks, or a :obj:`~pyrogram.types.RichListItem` to
give it a checkbox or its own number:

.. code-block:: python

    from pyrogram.enums import RichListStyle
    from pyrogram.types import RichList, RichListItem

    RichList([RichListItem("Buy milk", is_checked=True), RichListItem("Call Ana", is_checked=False)])

    # I. II. III.
    RichList(["First", "Second", "Third"], is_ordered=True, style=RichListStyle.UPPER_ROMAN)

Tables
^^^^^^

A :obj:`~pyrogram.types.RichTable` takes a list of rows. A cell is a text, or a :obj:`~pyrogram.types.RichTableCell` to
align it or to make it cover several columns or rows:

.. code-block:: python

    from pyrogram.enums import RichBlockAlignment
    from pyrogram.types import RichTable, RichTableCell

    RichTable([
        ["Movie", "Year"],
        ["**Avatar**", RichTableCell("2009", alignment=RichBlockAlignment.RIGHT)],
        [RichTableCell("More soon", colspan=2)]
    ], title="Movies", has_header=True, is_bordered=True, is_striped=True)

Photos, videos and other files
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

:obj:`~pyrogram.types.RichPhoto`, :obj:`~pyrogram.types.RichVideo`, :obj:`~pyrogram.types.RichAnimation`,
:obj:`~pyrogram.types.RichAudio` and :obj:`~pyrogram.types.RichDocument` take the same kinds of file as
:meth:`~pyrogram.Client.send_photo` and the other methods that send files: the path of a local file, an HTTP URL, a
file_id, an object such as ``message.photo``, or a file-like object. New files are uploaded when the message is sent. All of them take a ``caption`` and a
``credit``, and can be used inside other blocks too:

.. code-block:: python

    from pyrogram.types import RichAudio, RichDetails, RichDocument, RichHeading, RichPhoto, RichVideo

    await app.send_rich_message(chat_id, blocks=[
        RichHeading("Avatar"),
        RichPhoto("poster.jpg", caption="The **poster**", credit="20th Century Studios"),
        RichVideo("trailer.mp4", caption="Trailer", duration=150, width=1920, height=1080),
        RichDetails("Spoilers", [RichPhoto("https://example.com/ending.jpg", has_spoiler=True)]),
        RichAudio("theme.mp3", performer="James Horner", title="Main theme", duration=180),
        RichDocument("script.pdf")
    ])

Show several photos and videos together with a collage or a slideshow:

.. code-block:: python

    from pyrogram.types import RichCollage, RichPhoto, RichVideo

    RichCollage([RichPhoto("a.jpg"), RichPhoto("b.jpg"), RichVideo("c.mp4")], caption="Our **trip**")

To send the same file many times, upload it once and pass its file_id afterwards. The sent message has it:

.. code-block:: python

    message = await app.send_rich_message(chat_id, blocks=[RichPhoto("banner.jpg")])
    banner = message.rich_message.photos[0].file_id

    await app.send_rich_message(chat_id, blocks=[RichPhoto(banner)])

Telegram allows up to 50 media files in one message.

In ``html`` and ``markdown``, Telegram gets photos and videos from their URL:
``<img src="https://example.com/photo.jpg"/>``, ``<video src="https://example.com/video.mp4"/>`` or
``![](https://example.com/photo.jpg "Caption")``. To use other files there, give them a name with ``media`` and refer to
that name:

.. code-block:: python

    from pyrogram.types import InputRichMessage, RichPhoto, RichVideo

    await app.send_rich_message(chat_id, rich_message=InputRichMessage(
        html='<h1>Trip</h1><img src="tg://photo?id=beach"/><video src="tg://video?id=waves"></video>',
        media={"beach": RichPhoto("beach.jpg"), "waves": RichVideo("waves.mp4")}
    ))

Buttons
^^^^^^^

A :obj:`~pyrogram.types.RichButton` does exactly one thing: open a ``url``, send ``callback_data`` to the bot (handled
by :meth:`~pyrogram.Client.on_callback_query`), open a ``web_app_url``, copy ``copy_text`` to the clipboard, open the
profile of ``user_id``, log the user in with ``login_url``, start an inline query (``switch_inline_query`` or
``switch_inline_query_current_chat``) or nothing at all (``is_disabled``). To let the user choose only from some kinds
of chat, pass a :obj:`~pyrogram.types.SwitchInlineQueryChosenChat` as ``switch_inline_query_chosen_chat``. Its ``style`` is one of
:obj:`~pyrogram.enums.ButtonStyle`: ``PRIMARY``, ``DANGER``, ``SUCCESS``, ``LINK`` (shown as a link, for callback buttons
only) or the default.

The buttons of a :obj:`~pyrogram.types.RichButtonRow` stretch over the whole width, sharing it evenly. Pass an
``alignment`` (:obj:`~pyrogram.enums.RichBlockAlignment`) to keep them compact on the left, in the center or on the
right.

Drafts
------

Bots can show a message while it is still being written, for example by an AI, with
:meth:`~pyrogram.Client.send_rich_message_draft`. Call it again with the same ``draft_id`` to update the draft. A draft
disappears after about 30 seconds, so send the finished message with :meth:`~pyrogram.Client.send_rich_message`:

.. code-block:: python

    from pyrogram.types import RichThinking

    await app.send_rich_message_draft(chat_id, 1, blocks=[RichThinking("Thinking...")])

    async for text in write_answer():
        await app.send_rich_message_draft(chat_id, 1, markdown=text)

    await app.send_rich_message(chat_id, markdown=text)

Telegram doesn't take new files in drafts: use the file_id of files that are already on its servers.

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
use :obj:`~pyrogram.types.InputRichMessageContent` with the same arguments, and
:meth:`~pyrogram.Client.edit_inline_rich_message` to edit it later.

Received rich messages
----------------------

A received rich message is in :attr:`Message.rich_message <pyrogram.types.Message.rich_message>`, a
:obj:`~pyrogram.types.RichMessage`. Its ``text`` property gives the whole message as plain text. If ``is_partial`` is
True, get the full message with :meth:`~pyrogram.Client.get_rich_message`.

``rich_blocks`` gives the content as the same types that send it. Texts are strings with ``entities``, ``markdown`` and
``html``, like the text of a message, and files are objects such as :obj:`~pyrogram.types.Photo`:

.. code-block:: python

    from pyrogram.types import RichHeading, RichPhoto, RichTable

    for block in message.rich_message.rich_blocks:
        if isinstance(block, RichHeading):
            print("Heading:", block.text)
        elif isinstance(block, RichTable):
            for row in block.rows:
                print([cell.text for cell in row])
        elif isinstance(block, RichPhoto):
            await app.download_media(block.photo.file_id)

The blocks can be changed and sent again. Blocks that have no type of their own stay raw
:obj:`~pyrogram.raw.base.PageBlock` objects, and ``blocks`` holds the raw objects of the whole message.

A received rich message can be sent again as it is, for example after
:meth:`~pyrogram.Client.translate_rich_message`:

.. code-block:: python

    translated = await app.translate_rich_message("en", chat_id=chat_id, message_id=message_id)
    await app.send_rich_message("me", rich_message=translated)
