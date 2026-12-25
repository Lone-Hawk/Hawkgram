# Changelog

What changed in each Hawkgram release, newest first. Hawkgram is a fork of Pyrofork 2.3.69; the
[README](README.md) has an overview of what it does differently.

## Hawkgram 1.11.1: connections lost while starting

- **A connection lost at the moment it is ready is replaced at once.** Hawkgram went on using it until the next ping, up
  to 5 seconds later. Requests failed over and over in the meantime, so a big download could run out of retries and stop.

## Hawkgram 1.11.0: everything about HTML widgets

- **You can follow changes of HTML widgets.** `on_widget_data_updated` runs when the data of a widget changes, in a
  message or in a bot's profile, and when a bot replaces or removes its profile widget. It gets the new data in a
  `WidgetDataUpdated` object.
- **Bots can turn a message into a widget.** Pass `InputMediaWidget` to `edit_message_media` or `edit_inline_media`.
- **User accounts can send wallet queries to widgets.** `get_widget_query_answer` and
  `get_bot_profile_widget_query_answer` take `wallet` with `sign_data` or `msg_hash`, for data you signed or a
  transaction you sent. Hawkgram doesn't sign or send anything itself.
- **Replies to a widget in another chat show the widget**, in `ExternalReplyInfo.widget`.
- **Widget changes in channels no longer hide missed messages.** The update counter of the channel was saved as the one
  of the private chats, so private messages missed while offline could be skipped.
- **`edit_inline_media` uses `caption_entities`.** It ignored them, so the caption lost its formatting.

## Hawkgram 1.10.0: every kind of keyboard button

- **Every kind of keyboard button has a high-level form.** You no longer need `pyrogram.raw` for:
  - inline buttons that do nothing: `InlineKeyboardButton("Sold out", disabled=True)`;
  - buttons that ask for a poll: `KeyboardButton("Poll", request_poll=KeyboardButtonPollType())`, optionally only a quiz
    or only a regular poll;
  - buttons that ask the user to create a bot managed by yours: `request_managed_bot=RequestPeerTypeManagedBot(...)`;
  - `style` and `icon_custom_emoji_id` on `KeyboardButton` and `InlineKeyboardButtonBuy`;
  - `force_reply` on `ReplyKeyboardMarkup` and `InlineKeyboardMarkup`;
  - `allow_same_bot_chat` in `SwitchInlineQueryChosenChat`.
- **Bots can prepare buttons for their Mini Apps.** `save_prepared_keyboard_button` stores a button that asks for a user,
  a chat or a new bot, and `get_prepared_keyboard_button` gets it from a user account.
- **Received keyboards can be sent again.** Buttons of a type Hawkgram doesn't know were read as `None`, and buttons that
  ask for a chat with certain admin rights kept raw objects; sending either crashed. Unknown inline buttons are now read
  as disabled ones, and other unknown buttons as their text. Buttons that ask for users or chats also keep their
  `button_id`, and buttons with both a color and an icon keep the icon.
- **Buttons ask for the right admin rights.** For `user_privileges` and `bot_privileges`, "edit stories" was taken from
  "post stories", and the rights to manage topics and direct messages were ignored.
- **`message.click("label")` works on reply keyboards.** It raised `AttributeError` when the keyboard had plain buttons.
  Buttons that share something, such as a contact, now raise `ValueError` because `click` can't press them.
- **An inline button without an action gives a clear error.** It now raises `ValueError` with the text of the button.

## Hawkgram 1.9.1: handlers that are normal functions

- **Handlers that are normal functions (`def`) work.** In handlers for messages, business messages, button presses,
  errors, disconnections and next steps, calls such as `message.reply("Hi")` did nothing, and the handler ended with a
  `TypeError`. They now run in a thread, so they can also block without stopping the bot. If such a function starts tasks
  itself, with `asyncio.create_task`, make it `async def`: there is no event loop in its thread.
- **Normal functions also work in programs started with `asyncio.run`.** Their calls used the wrong event loop there, in
  all kinds of handlers.
- **Normal functions can hold conversations.** They can use `ask` in many chats at once, and `stop()` ends those
  that still wait for an answer, with an `asyncio.CancelledError`.

## Hawkgram 1.9.0: reliability and security

- **Restricting a member to text messages works.** `ChatPermissions(can_send_messages=True)`, the example in the docs,
  denied nothing, and even lifted restrictions the member already had. `can_send_messages=False` still allowed photos,
  stickers, files and links. Media you don't mention is now denied in both cases. A single right that you deny, such as
  stickers, is also denied when you allow media as a whole. The `ChatPermissions` object you pass is no longer changed.
- **Subscriptions are only paid when you agree to them.** `send_payment_form` checked the price against
  `max_star_count`, but not whether Telegram would take it again every month. Such an invoice now raises `ValueError`
  with the price and the period, unless you pass `allow_subscription=True`.
- **Stopping the client works while a conversation is open.** `stop()` and `restart()` waited forever for an `ask` or
  `listen` that nobody could answer any more. Such handlers are now cancelled: they get an `asyncio.CancelledError`,
  so their `finally` blocks run. Handlers that are doing something get 30 seconds to finish. A handler can also stop
  the client itself.
- **Made-up data can't freeze the client while it connects.** Someone between you and Telegram, such as the owner of a
  proxy, could use up all memory or keep the program busy for hours with one small packet during the key exchange.
  Such data is now refused.
- **A flood of updates can't use up all memory.** Updates that came in faster than your handlers finished were kept
  without a limit. Now at most 20,000 wait; beyond that, new ones are dropped, with a warning in the log. Change the
  limit with `Client(max_queued_updates=...)`, or pass `None` for no limit. Updates fetched after a restart or a gap
  wait for room instead of being dropped.
- **You notice when the session was deleted.** When Telegram doesn't know the login any more, the `on_disconnect`
  handler is now called and the connection is closed. Before, the client looked connected but did nothing. `stop()`
  also works then, instead of raising `Unauthorized` before everything was closed.
- **The folder of a file stays private.** Uploads told Telegram the full path of the file. When you sent an opened file,
  such as `open("/home/me/report.pdf", "rb")`, the path was also sent as the file's name. Now only the name is sent.
- **A wrong custom emoji or mention no longer stops a message.** `<emoji id="...">` with a missing or invalid id, a
  Markdown image such as `![cat](https://...)` and a `tg://user` link with an impossible id raised an error. Their text is
  now sent as plain text.
- **`get_payment_form` works.** It failed with `AttributeError` for every form. Forms for gifts have no bot, title or
  description, so these are `None` there.
- **`send_paid_media` can upload videos and animations.** It failed with `AttributeError` for all that weren't a file_id.
- **Gifts of channels work in `set_gift_resale_price` and `set_pinned_gifts`.** The first didn't find the channel with a
  MongoDB session, and the second always failed for them. Ids that make no sense now raise `ValueError`.
- **`cryptography` 50.0.0 or newer is required.** Older versions have known security problems, none of them known to be in
  the part Hawkgram uses. pip updates it together with Hawkgram. On Intel Macs, 32-bit Windows and PyPy 3.10 there are
  no ready-made packages of these versions, so pip has to build it there, which needs Rust.
- **Releases are built with fixed tools, after the tests pass.** The newest version of each build tool used to be
  installed at that moment. Now only known files are, checked by their hashes.
- **Bots can upload files in rich messages.** Since 1.7.0, a photo, video or other file given as a path, URL or file
  object failed for bots with `PEER_ID_INVALID`; only file_ids worked. Files are now uploaded for the chat the message
  goes to.
- **Open conversations no longer stop the bot.** A handler that waits for an answer, with `ask`, `listen`,
  `wait_for_message` or `wait_for_callback_query`, kept one of the client's `workers` busy until the answer came. With
  as many open conversations as workers, the bot handled nothing more, not even the answers. Another worker now takes
  over while a handler waits. Handlers can also be added and removed during a conversation. This covers `async`
  handlers; handlers that are normal functions still occupy a worker.
- **Messages are no longer lost when their sender's details can't be fetched.** If that request timed out or was
  refused, the message and all the updates that came with it were dropped.
- **Updates that Telegram skips are fetched.** When too many updates were missed, Telegram only says so and leaves it
  to the client to fetch them, which Hawkgram didn't do. Updates from before the client started are still skipped,
  unless you use `skip_updates=False`.
- **`skip_updates=False` recovers everything that was missed.** In a channel with many missed messages only the first
  part was recovered, and one chat that couldn't be read kept the client from starting.
- **A lost connection is replaced by exactly one new connection.** It is often noticed in two places at once, and each
  connected again, leaving a connection open that nothing used. A client stopped while it was reconnecting also left
  one open.
- **Connecting waits between attempts, and tells you when Telegram refuses.** Hawkgram tried again immediately and
  forever. It now waits 1, 2, 4 and up to 15 seconds, or as long as Telegram asks. If Telegram refuses the client, for
  example because of a wrong `api_id`, `start()` raises the error instead of never returning.
- **One message that Hawkgram doesn't know no longer affects others.** Telegram often sends several messages together.
  If one was of an unknown kind, for example from a newer version of Telegram, all of them were lost, including answers
  to requests, and the client reconnected. Now only the unknown one is ignored.
- **`ask` and `wait_for_message` work after `Client.restart()`.** They never got an answer after a restart or after
  stopping and starting the same client.
- **Requests lost with a connection are sent again right away.** They waited for their timeout, 15 seconds by default.
  After reconnecting, Hawkgram now asks Telegram which requests never arrived and sends only those again, so nothing is
  done twice.
- **Fewer reconnects, and fewer messages sent twice by Telegram.** Hawkgram closed the connection when Telegram sent it a
  message again, kept using an expired session salt while idle, and didn't confirm the last few messages it got, so
  Telegram kept sending them.
- **Connections for uploads and downloads are closed when they aren't used.** A big upload opens up to 14 of them, and
  they stayed open until the client stopped. They are now closed after 10 minutes without use, and the next transfer
  opens them again without a new login. Change the time with `Client(media_session_idle_timeout=...)`, in seconds, or
  pass `None` to keep them open.
- **Requests wait longer when Telegram's servers have errors.** All retries were over after about 5 seconds. The waits now
  grow from half a second to 4 seconds, so a request can survive about half a minute of errors.
- **Media is never sent again after it was sent.** If Telegram's answer didn't have the sent message, `send_photo` and
  the other methods for media sent the file again, until an answer had it. They now return `None` in that case.
- **Photo file_ids from the Bot API work.** Current ones failed with `Unknown thumbnail_source`.
- **Formatting that splits an emoji no longer fails.** Reading `text.html` or `text.markdown` of such a message raised
  `UnicodeDecodeError`. The whole emoji is formatted instead.
- **`get_dialogs` goes on after a chat without its last message**, for example one that was deleted, instead of raising
  `AttributeError`. No chat is returned twice.
- **`promote_chat_member` works in basic groups.** Any privilege makes the user an administrator there, and none
  removes them.
- **`change_cloud_password` keeps the password hint** unless you pass a new one. It was removed without a word. Pass
  `new_hint=""` to remove it.

## Hawkgram 1.8.1: sending received rich messages again

- **Received rich messages can be sent again when they contain hashtags, mentions or links that Telegram detected.**
  Hawkgram sent these back in a form that only Telegram uses, so Telegram could refuse the message. The same goes for
  maps, login buttons and buttons that open a user's profile. Users mentioned by name keep their mention. This applies
  to sending, editing, drafts, ephemeral messages, inline results, translating and composing, with a whole message as
  well as with blocks from `rich_blocks`.

## Hawkgram 1.8.0: complete rich messages

- **Every kind of rich message block can be built without raw Telegram objects.** New blocks:
  - `RichAnimation` (GIFs), `RichAudio`, `RichVoice` and `RichDocument`. Like `RichPhoto` and `RichVideo`, they take a
    local file, a URL, a file_id or a file object, with an optional caption and credit.
  - `RichCollage` and `RichSlideshow` show several photos and videos together or one at a time.
  - `RichTable`, with `RichTableCell` to align cells or make them cover several columns or rows.
  - `RichMap`, `RichPullQuote`, and `RichAnchor` to link to a place in the same message.
- **Lists can have checkboxes and other numbering.** Use `RichListItem` for a checkbox or an item's own number, and
  `style=` for letters or Roman numerals.
- **Texts in blocks can be made of pieces.** Pass a list instead of a string to mix formatted text with `RichText`
  (subscript, superscript, highlighted), formulas, buttons and `RichDate`, a date shown in the reader's language.
  `RichText` can also have its own parse mode, for example none for a user's name.
- **Bots can show a rich message while it is being written.** `send_rich_message_draft` shows and updates a preview,
  with `RichThinking` as a placeholder.
- **Rich messages sent through inline mode can be edited**, with `edit_inline_rich_message`.
- **HTML and Markdown can use your own files.** Pass them as `media=` to `InputRichMessage` and refer to them by name.
- **Received rich messages can be read block by block.** `RichMessage.rich_blocks` gives the content as the same types
  that send it: headings, tables with their cells, lists with their checkboxes, photos and so on. Texts are strings
  with `entities`, `markdown` and `html`. The blocks can be changed and sent again. `RichMessage.blocks` still holds
  the raw objects.
- **Buttons in rich messages can do more:** log a user in, start an inline query, or be disabled.
- **Inline query buttons can limit which kinds of chat the user chooses from**, with the new
  `SwitchInlineQueryChosenChat`, in rich messages and in normal inline keyboards. In received keyboards, such a button
  now has `switch_inline_query_chosen_chat` instead of `switch_inline_query`; before, the limits were lost.
- **Fixed:** `RichButton(user_id=...)` used a form that Telegram only uses in messages it sends to you, so Telegram
  could refuse the message.

## Hawkgram 1.7.0: photos and videos in rich messages, fewer MongoDB requests

- **Rich messages can have photos and videos.** The new `RichPhoto` and `RichVideo` blocks show a photo or video from a
  local file, a URL, a file_id or a file object, with an optional caption, credit and spoiler. They work inside other
  blocks, such as `RichDetails`, and everywhere blocks are accepted. Before, photos and videos only worked from a URL
  in HTML or Markdown, or with raw Telegram objects.
- **MongoDB sessions ask the database far less.** Every answer and update from Telegram lists the users and chats in
  it, and all of them were written to the database each time, even when nothing about them had changed. Only new and
  changed ones are written now, plus an unchanged one once an hour so its username stays valid. The session's own
  values (data center, login key and so on) are read once when the client starts, and the 10,000 users and chats used
  last are kept in memory, so sending to them needs no lookup by ID. The data in the database keeps its format.
- **Run one client per MongoDB session at a time.** Because of the above, a running client doesn't notice when
  something else changes its session in the database. It reads the session again when it starts.

## Hawkgram 1.6.0: rich messages from blocks

- **Rich messages can be built from blocks.** Before, a rich message could only be written in HTML or Markdown,
  so collapsible sections, styled buttons inside the message and footers needed raw Telegram objects. New types
  build it piece by piece: `RichHeading`, `RichParagraph`, `RichFooter`, `RichDivider`, `RichQuote` (can start
  collapsed), `RichDetails` (a title that opens when tapped), `RichList`, `RichCode`, `RichMath` and
  `RichButtonRow` with `RichButton` (links, callbacks, Web Apps, copy-to-clipboard or a user's profile, in the
  primary, danger, success or link style). Texts in blocks use the usual Markdown and HTML formatting. Pass them as
  `blocks=` to `send_rich_message`, `edit_rich_message` and `InputRichMessageContent`, or wrap them in the new
  `InputRichMessage` to choose a parse mode. Raw page blocks still work inside the list, for blocks with no type
  of their own yet.
- **Ephemeral messages can be rich messages.** `send_ephemeral_message` and `edit_ephemeral_message` take a
  `rich_message`. Pass a text too and apps that can't show rich messages show the text instead. `text` is now
  optional, but one of the two is required.
- **Lists of blocks without content are read correctly.** When a list of Telegram objects ended with one or two
  objects that carry no data, such as a divider at the very end of a received message, Hawkgram read them as
  numbers and misread everything after them. It now always reads such lists as objects. Reading lists is also a
  little faster, because the rest of the data is no longer measured for each list.
- `enums.ButtonStyle` has a new `LINK` style, for buttons in rich messages (other buttons show the default style),
  and the new `enums.RichBlockAlignment` places a row of buttons left, centered or right.

## Hawkgram 1.5.0: Telegram API layer 237, HTML widgets, chat and forum fixes

- **Updated to Telegram API layer 237.** The schema moved from layer 229 to layer 237, adding 236 new types and
  methods in `pyrogram.raw`: the TON wallet, on-chain gifts, the channel feed, bot widgets, SIM binding and more (see
  "Telegram API layer" in the README). Messages that carry the new service actions, widgets or the TON address entity are
  parsed instead of being dropped.
- **`BotVerification.description` keeps its formatting.** Layer 237 sends the verification description with
  formatting. `description` is still a plain string, and the new `description_entities` holds its entities. Without
  this change `description` would have been a raw Telegram object.
- **Bots can send HTML widgets.** A widget is a small HTML app shown in a message. `send_widget` sends one (or a
  shared widget again by its ID), `edit_message_widget_data`, `edit_inline_widget_data` and `edit_widget_data` update
  its data, and `on_widget_query` with `answer_widget_query` (or `query.answer()`) handles the queries it sends to the
  bot, including the ones that carry a TON wallet signature or transaction. Received widgets are in `Message.widget`
  (`MessageMediaType.WIDGET`). Bots can also fill in their profile widget (`edit_bot_profile_widget_data`,
  `edit_bot_profile_widget_chat_data`), shown in `Chat.bot_profile_widget` from `get_chat`. User accounts can query
  widgets and read their public data (`get_widget_query_answer`, `get_widget_public_data` and the profile versions),
  and inline results can carry widgets (`InputWidgetMessageContent`). A widget whose HTML can't be read, or would
  unpack to over 1 MB, comes through as a message without the widget.
- **A few raw functions changed in layer 237.** If you call them through `pyrogram.raw`: `channels.ToggleForum` now
  needs `sidebar`, `payments.GetStarGiftWithdrawalUrl` takes `tmp_password` instead of `password`,
  `bots.SetCustomVerification` takes a `TextWithEntities` as `custom_description`, and
  `InputPasskeyCredentialFirebasePNV` was removed by Telegram.
- **`Chat.max_reaction_count` can always be read.** Reading it on a chat that didn't come from `get_chat`, such as
  `message.chat` or a chat from an update or `get_dialogs`, raised `AttributeError`, and a value passed to
  `Chat(max_reaction_count=...)` was dropped. It's now `None` when Telegram didn't send it.
- **`delete_forum_topic` raises errors like every other method.** Any failure, such as a wrong topic ID or missing
  admin rights, was printed to the console and turned into `False`, so you couldn't tell why it failed. It now raises
  Telegram's error (for example `TopicIdInvalid` or `ChatAdminRequired`). If your code checks for `False`, catch
  `RPCError` instead.
- **Long chats and big forum topics are deleted completely.** Telegram works through a long history in parts and
  asks for the request again until it's done. These methods sent it once, so only the first part was done:
  `delete_chat_history` (in private chats and basic groups), `delete_forum_topic`, `leave_chat(delete=True)`,
  `delete_user_history`, `unpin_all_chat_messages` and `read_poll_votes`. They now repeat it until everything is
  done. The counts returned by `delete_chat_history` and `unpin_all_chat_messages` cover all the parts, and
  `delete_user_history` no longer returns `False` when only the first part had nothing to delete.

## Hawkgram 1.4.0: faster downloads, uploads and flood waits that don't fail them

- **Big uploads use many connections by default.** Uploads over 10 MB now go over 8 connections for bots, 12 for
  users and 14 for premium users, two parts at a time on each. Before, `upload_connections` had to be set and
  defaulted to 1. You can still set it to any number.
- **Downloads go over several connections.** A file whose size is known is fetched in 1 MiB chunks over 5
  connections, three chunks at a time on each (6 connections with four each for premium users), so 15 to 24
  requests at once. Set `Client(download_connections=N)` to change the number of connections. Downloads to disk write
  each chunk straight to its place in the file. In-memory downloads and `stream_media` still get the chunks in order,
  with at most 64 MiB fetched ahead of the reader, shared by all of them. A chunk that fails, or is shorter or longer
  than the file's size says, fails the download, so a file with holes is never saved.
- **Flood waits no longer fail a transfer.** A part or chunk that gets a flood wait waits it out and is sent again
  (up to 16 times, for waits of up to 5 minutes), instead of failing the whole transfer whenever Telegram asked for
  more than 10 seconds. Bots and users without premium are paced to a set number of requests per second. After a
  flood wait the pace slows down, then speeds back up while parts go through. A transfer during which nothing went
  through for 15 minutes is ended with `TimeoutError`.

## Hawkgram 1.3.1: no more RANDOM_ID_DUPLICATE between bots

- **Messages get truly random identifiers.** Each message's `random_id` was made from the current second plus a
  counter that starts again every second, so the first message every program sent in a given second carried the same
  number. When two of them reached the same chat at once, such as a bot answering a command the instant it was sent
  by another bot or userbot, Telegram refused the second one with `RANDOM_ID_DUPLICATE`. Since 1.3.0 that error is
  no longer retried, so the message was simply lost. Identifiers are now 64 random bits. Your own
  `random_id` / `random_ids` are used as before.

## Hawkgram 1.3.0: sends that never go out twice

- **New: `random_id`.** `send_message`, `send_document`, `send_cached_media`, `copy_message` and `Message.copy` (and
  the other send methods `copy` can use) take your own identifier for the message; `send_media_group` takes
  `random_ids`, one per item. Telegram sends one message per identifier: sending again with the same one, say after
  your bot crashed or an answer was lost, sends nothing new and returns the message sent the first time, across
  restarts and sessions. Derive the identifier from something stable, such as a row in your database, and a retried
  send can't reach the chat twice. Checked against the real servers for a text, a file and an album.
- **`send_media_group` returns the messages in the order of `media`.** Telegram may list them in another order (an
  album sent again comes back reversed); they are now sorted by the identifier of each one.
- **`RANDOM_ID_DUPLICATE` is no longer retried.** It was treated like any internal server error and sent again up to
  ten times, which only got the same answer.

## Hawkgram 1.2.0: faster big uploads

- **New: `upload_connections`.** `Client(upload_connections=8)` sends uploads over 10 MB over 8 connections instead of
  one. Each connection tops out at a few MiB/s, so this is the way to go faster: in a benchmark, a server far from the
  account's datacenter went from about 4 MiB/s to about 19 MiB/s. The default stays at 1, so nothing changes unless you
  set it.

## Hawkgram 1.1.0: smoother transfers

- **Uploads and downloads no longer block the bot while the disk works.** Every part of a file was read or written on
  the event loop, so a slow disk paused everything else the client was doing (handlers, pings, other transfers). Files
  are now read and written in a thread.
- **Upload progress reaches 100% when the upload is done.** The progress callback was called when a part was queued,
  before it was sent, so with big files it showed 100% while the last parts were still uploading. It now counts the
  parts Telegram has confirmed, one callback at a time, and the reported size only grows.
- **New: `progress_interval`.** `Client(progress_interval=5)` calls progress callbacks of uploads and downloads at most
  every 5 seconds (always for the first and the last part), for bots that edit a status message from the callback.
  `save_file` takes it for one upload. By default every part is reported, as before.
- **Cancelling a request no longer breaks obfuscated connections.** With the obfuscated TCP transport, a send that was
  cancelled while it was being encrypted broke the connection for every message after it.

## Hawkgram 1.0.11: review follow-ups

- **A file Telegram's CDN can't finish sending is no longer saved as complete.** When the file couldn't be put back on
  the CDN (`VolumeLocNotFound`), the download stopped where it was and the partial (or empty) file was saved as the
  whole file. A CDN could also end a file early, exactly between two parts, without it being noticed. Both now fail
  the download: `download_media` deletes the partial file and returns `None`, `stream_media` raises the error.
- **`Message.text.markdown` and `.caption.markdown` escape text that looks like markup** (behaviour change). Text a
  user typed, such as `**`, `>` at the start of a line or `[x](tg://user?id=…)`, became real formatting, quotes and
  mentions when a bot sent the result again with Markdown. Such characters now get a backslash, and the Markdown
  parser reads a backslash before `` * _ - ~ | ` [ ] ( ) > ! `` or another backslash as "plain character" (not in
  code, where a backslash stays a backslash).
- **HTML parsing keeps the spaces in the text.** A `>` in the text of a message starting with a tag was taken for the
  end of that tag, so `<b>5 > 3</b>` became "5 >3" (also quotes in the default parse mode), and in
  `<i><b>x </b>c</i>` the space before `</b>` was lost. Only whitespace around the tags at the beginning and the end
  of the text is stripped now, as intended.
- **A download named by the sender no longer replaces a file already in the folder** (behaviour change). Anyone could
  send a document named like a file the bot keeps in its download folder and have it replaced. Such a download now
  gets a free name like `name (1).ext`. A name you pass to `download_media` still replaces the file, as before.
- **`delete_stories` raises errors** (behaviour change). Every error, a flood wait too, was printed to stdout and
  turned into `False`.
- **`Message.ask` only quotes the message in groups**, as documented. It quoted it in private chats too.
- **Errors in raw update handlers are logged.** They disappeared without a trace for updates that have no parsed
  form (and so no error handler).
- **The updates watchdog keeps running after an error.** One failed request ended it for good, so the client stopped
  asking Telegram to resume updates after long quiet periods.

## Hawkgram 1.0.10: payment safety and review fixes

- **`send_gift` and `send_payment_form` only pay the price you agreed to** (behaviour change). They paid whatever
  the gift or invoice cost, so a bot passing on a gift id or an invoice link from a user could be made to spend any
  amount of the account's Stars. Pass `max_star_count` to pay up to that many Stars. Without it, or when the price
  is higher or not in Stars, `ValueError` is raised (saying the price) and nothing is paid, like `transfer_gift`,
  `upgrade_gift` and `send_resold_gift` since 1.0.9.
- **Payments are never sent twice by an automatic retry.** When a request timed out, lost its connection or got an
  internal server error from Telegram, it was sent again up to 10 more times, although Telegram may already have
  carried it out. Payments, Star subscription payments and Star refunds are no longer sent again: the error is
  raised (a timeout says that the request may have gone through), so check `get_stars_transactions` before trying
  again. Other requests are still retried as before.
- **`send_gift` can send a gift with a text.** Any text without formatting made it fail with `TypeError` before
  anything was sent.
- **Every part of a file downloaded from Telegram's CDN is checked.** Only the parts whose hashes Telegram happened to
  return were verified, so a CDN server could change the others (or all of a chunk, when no hash came back) without
  it being noticed. Each part must now match a hash from Telegram for exactly its offset, or `CDNFileHashMismatch`
  is raised and the download fails.
- **`Message.ask` only takes the answer of the user it asks** (behaviour change). In a group, the next message from
  anyone was returned as their answer. On a message you sent yourself, anyone may still answer.
  `wait_for_message` has a new `user_id` parameter for the same. Two waits in one chat (e.g. two users answering a
  bot at the same time) no longer cancel each other: the first one used to never get its answer.
- **Clients work with a clock a few minutes slow.** Telegram accepts requests up to 300 seconds old, so it didn't
  complain about such a clock, but its answers looked more than 30 seconds in the future and were all dropped, with
  the connection, again and again. Telegram's time is now taken from an answer to a pending request, and from the
  key exchange when a new authorization key is made.
- **Business account methods work.** `get_business_account_star_balance`, `get_business_account_gifts`,
  `delete_business_messages` and `transfer_business_account_stars` raised `TypeError` on every call.
  `transfer_business_account_stars` refuses (`ValueError`) to pay more than `star_count`.

## Hawkgram 1.0.9: security review fixes

- **`Message.text.html` and `.caption.html` escape all of the text.** Text before, after or outside of any formatting
  was returned as is, so a user who typed `<b>` or `<a href="tg://user?id=…">` got real formatting and mentions when a
  bot sent the result again with HTML parsing (and HTML injection if it was shown on a web page). A code block's
  language and a link's URL are now escaped too, so they can't break out of their attribute.
- **Clients using MongoDB sessions can upload files by path again.** Since 1.0.1 the session file check raised
  `TypeError` for every `send_document`, `send_photo`, etc. given a file path when `mongodb=` was used.
- **Failed downloads are no longer saved as complete files.** When a download broke off (a lost connection, an error
  from Telegram) or a part from Telegram's CDN failed its integrity check, `download_media` saved what it had as if
  it were the whole file and returned its path. It now deletes the partial file, logs the error and returns `None`,
  as documented. `stream_media` raises the error instead of silently ending early.
- **Failed uploads raise their error.** When a part of a file couldn't be uploaded (a lost connection, an error
  from Telegram such as a flood wait), the error was only logged: the upload went on and `save_file` returned a
  file with a missing part, or `None`, so `send_document` and the other send methods failed later with an
  unrelated error. The upload now stops and the error is raised.
- **Requests retried after a `BadMsgNotification` return their real result.** The notification itself was returned
  as the answer, so the method failed with an unrelated error (or `IndexError`) even when the retry worked. If the
  server keeps rejecting the request, `BadMsgNotification` is raised.
- **Clients work on machines whose clock is off.** Telegram rejects messages whose time is more than 30 seconds
  ahead of or 300 seconds behind its own, and its answers then looked too old or too new to be accepted, so
  requests timed out and the connection kept restarting. Telegram's time is now taken from its rejection (only
  when it answers a pending request) and used from then on; a warning says how far off the clock is.
- **`delete_messages` only deletes messages of the chat you give it.** Private chats and basic groups share one
  sequence of message ids, and Telegram's delete request for them names no chat, so `delete_messages(chat_id, 6)`
  deleted message 6 wherever it was. A bot that checked a user's rights in one group could be made to delete a
  message in another. Ids of messages in other chats are now ignored (this costs one extra request).
- **`send_payment_form` no longer fails after the stars are spent.** Reading the result raised `AttributeError` or
  `KeyError` for some answers, or returned `None`, although the payment had gone through, so a caller retrying the
  "failed" call paid again. It now always returns the list of bought photos and videos, which is empty when the
  invoice isn't for paid media, and it reads all of them instead of only the first message's.
- **`transfer_gift` and `upgrade_gift` no longer spend Stars unless you allow it** (behaviour change). When Telegram
  asked for payment, they paid whatever the price was, without saying so. Now they raise `PaymentRequired` by default;
  pass `max_star_count` (also on `Gift.transfer` and `Gift.upgrade`) to pay up to that many Stars. A higher price, or
  one that isn't in Stars, raises `ValueError` and nothing is paid.
- **`send_resold_gift` only pays the price you agreed to** (behaviour change). It paid whatever the resale price
  was at that moment, even if the seller had just raised it, and then failed with `AttributeError` although the
  gift was bought. Pass `max_star_count` (usually the price you saw); without it, or if the gift now costs more,
  `ValueError` is raised, saying the current price, and nothing is paid. The bought gift's message is returned.
- **Busy clients write their session file far less often.** Every incoming update was committed (and synced to disk)
  to the `.session` file on its own, several times, blocking the client meanwhile. Peers and update states are now
  committed together at most once a second, and when the client stops.
- **Downloads and uploads reuse their connections.** Every file opened a new connection, and a file stored in
  another data center also needed a new encryption key and a new login there, every time, which made each transfer
  slower and could run into Telegram's rate limits. One connection per data center is now kept until the client stops,
  and shared with inline message edits. A connection whose login to another data center failed is no longer kept
  (inline edits on that data center used to keep failing).
- `sleep_threshold` passed to `invoke` now also applies after a request was retried because of a network error;
  the retry used to fall back to the default threshold and wait out flood waits you asked to receive.
- A private or group message that arrives in short form no longer raises `AttributeError` in the update task when
  Telegram has nothing more to send for it (an empty or too long difference).
- `leave_chat` forgets a channel's update state only after the channel was left, and also when it was given a
  username or link. The state used to be looked up by the `chat_id` as given (so usernames never matched), removed
  before leaving even if leaving failed, and only with `skip_updates=False`.
- **`delete_chat_history` no longer deletes a whole channel history when given a date range.** `min_date`,
  `max_date` and `just_clear` were ignored for channels and supergroups, so the whole history up to `max_id` was
  deleted; they now raise `ValueError` there. The number of deleted messages is counted from all of Telegram's
  updates instead of raising `IndexError` (after deleting) when there were none.
- **MongoDB sessions: `log_out` really deletes the session.** Errors while deleting were silently ignored, and
  `remove_peers=True` never removed anything (it used `remove()`, which current MongoDB drivers don't have). Peers
  and usernames are now removed when asked, the update states always, and errors are raised.
- **Downloads with problem names work on Windows.** File names chosen by the sender with characters Windows doesn't
  allow (`<>:"|?*`) made the download fail, trailing dots and spaces were silently dropped, and device names such as
  `CON` or `NUL.zip` sent the file to a device; these names are now adjusted. Two downloads with the same name at the
  same time no longer share a temporary file (one used to fail or truncate the other).
- `enable_cloud_password` and `change_cloud_password` check the server's parameters for the new 2FA password, like
  logging in already did, and refuse unknown or unsafe ones instead of hashing the new password with them.
- Hashing a 2FA password (for logging in, changing or removing it, transferring chat ownership, or a bot button
  that asks for it) runs in a thread instead of blocking the client's event loop while it computes.

## Hawkgram 1.0.8: folder links

- **`export_folder_link` returns the new link.** It raised `NameError` after Telegram had already created the link,
  so the call failed even though the link existed.
- **Folder links share the right chats.** A folder's pinned and included chats are each shared once, and its excluded
  chats never are. Folders with excluded or pinned chats used to send their included chats two or three times, and
  pinned chats were left out of the link.

## Hawkgram 1.0.7: Python 3.14 event loops

- **A client created outside of a running event loop works with `asyncio.run`.** A client defined at module level
  and started inside `asyncio.run(main())` now runs on that loop. Its update workers used to be scheduled on another
  loop that never ran, so handlers never fired and `listen`/`wait_for_message` failed with "attached to a different
  loop".
- **Handlers added before the loop starts are registered at once**, e.g. with `@app.on_message()` at import time.
  They used to wait for a task on the loop the client was created with, so they were lost when the client was
  started with `asyncio.run`. Removing a handler that doesn't exist now raises `ValueError` right away.
- **`app.run()` no longer depends on a current event loop.** Since Python 3.14 `asyncio` no longer creates one
  implicitly, so `app.run()` raised `RuntimeError` when `asyncio.run()` had been used between creating the client and
  running it. A new loop is created when there's none, or when the current one is closed.
- Callback query handlers no longer use `asyncio.iscoroutinefunction`, which is deprecated since Python 3.14.

## Hawkgram 1.0.6: messages with formatted dates

- **Messages with a formatted date are no longer dropped.** `MessageEntityType` was missing `FORMATTED_DATE`, so
  parsing any message that contained one raised `ValueError` and the update never reached a handler. The entity now
  has its own type, exposes the shown point in time as `MessageEntity.date`, and keeps its display format when the
  message is sent again.
- **A message entity of an unknown type no longer makes the whole message unparsable.** Entity types added by a newer
  API layer are parsed as `MessageEntityType.UNKNOWN`.

## Hawkgram 1.0.5: bounded unknown_errors.txt

- **`unknown_errors.txt` no longer grows without limit.** When it reaches 1 MiB it is moved to
  `unknown_errors.txt.1`, replacing the previous one, so the two files take about 2 MiB at most and the latest errors
  are always kept.
- **Unknown Telegram errors are no longer lost** when `unknown_errors.txt` can't be written, for example in a read-only
  folder. The write failure used to replace the error itself; now the error is raised as usual.

## Hawkgram 1.0.4: current key exchange encryption

- **The auth key exchange uses RSA_PAD**, Telegram's current scheme for encrypting the data sent to the server when a
  new session key is created. The data is wrapped in AES-256-IGE under a random temporary key with a SHA-256 hash
  before the RSA encryption, replacing the older RSA of a SHA-1 hash, the data and random padding.
- The key exchange names the data center the key is created for (`p_q_inner_data_dc`), as Telegram's documentation
  requires together with RSA_PAD.
- Telegram's current production and test server keys are included and always preferred, since Telegram only accepts
  RSA_PAD with them. Test mode (`test_mode=True`) uses the test servers' key, which was missing.
- When Telegram rejects the key exchange, the error names the server's error code instead of `KeyError: 0`.
- Verified by creating new session keys on all five production data centers and on the test servers. Existing
  sessions are not affected.

## Hawkgram 1.0.2: maintained dependencies

- **`pyaes` replaced with `cryptography`.** When TgCrypto isn't installed, AES now runs in compiled code from the
  actively maintained `cryptography` package instead of the unmaintained pure-Python `pyaes` (last release 2017).
  The output is identical to before.
- **`pysocks` replaced with `python-socks`.** Proxy connections (SOCKS4, SOCKS5 and HTTP) use the maintained
  `python-socks` package instead of `pysocks` (last release 2019). The proxy handshake no longer blocks the client
  while it waits. Proxy settings are unchanged.
- The forked `tgcrypto-pyrofork` and `pymediainfo-pyrofork` dependencies are capped at their latest reviewed
  releases, so a new release is only installed after it has been reviewed.

Reinstall Hawkgram after updating so the new dependencies are installed.

## Hawkgram 1.0.1: security fixes

All the issues below were inherited from Pyrofork. Updating is strongly recommended, especially on Linux and macOS.

- **Downloads could write files anywhere (Linux and macOS).** A document whose file name contained backslashes
  could be saved outside the download folder, overwriting any file the program can write. File names from other
  users are now reduced to a single component, and downloads can never leave their target folder.
- **Messages could freeze the client.** A crafted 4096-character text took about 8 seconds to parse as Markdown,
  blocking all handlers; it now takes milliseconds.
- **Session files were readable by other users of the computer (Linux and macOS).** They are now created, and
  tightened if needed, with owner-only permissions.
- **Session files are never uploaded by path**, so a bot passing user input to `send_document` and similar methods
  can't be tricked into sending its own session.
- **Stricter protocol checks:** the integrity of incoming messages is verified before they are parsed, the auth key
  exchange validates the server's answer before sending anything and requires the server's key confirmation, 2FA
  only accepts Telegram's known safe parameters, and every incoming message is checked against the clock.
- **Logs no longer contain secrets:** debug logs record request and response types instead of their contents.
- Hardened CI: pinned actions, read-only permissions, and building separated from publishing.

## Hawkgram 1.0.0: the first release

Changes compared to Pyrofork 2.3.69 (Telegram API layer 223).

### Telegram API layer 229

- Updated the Telegram API schema from layer 223 to layer 229, adding about 185 new types and methods (communities,
  rich messages, ephemeral messages, AI compose tones, web browser settings and more), available through `pyrogram.raw`.
- Keyboards follow Telegram's new button model. `InlineKeyboardButton`, `KeyboardButton`, `LoginUrl` and
  `InlineKeyboardButtonBuy` work exactly as before; only the underlying raw types changed.
- `send_poll` and `stop_poll` send the poll `hash` that Telegram now requires, and quiz answers are sent as option
  indexes. Missing vote counts in poll results are treated as 0.
- `join_chat` understands Telegram's new join result, including chats protected by a guard bot.

### New features

- **Communities**: groups of supergroups, channels and bots. Create them, list the ones you joined, manage requests to
  add chats, hide or remove chats, ban members and collapse them in the chat list. Communities are regular `Chat`
  objects (`ChatType.COMMUNITY`), and `get_chat` returns their chats and description.
- **Ephemeral messages**: messages visible to a single user of a chat. Send, edit and delete them, manage the welcome
  messages shown to new members, and handle them with `on_ephemeral_message`, `on_edited_ephemeral_message` and
  `on_deleted_ephemeral_messages`. Button clicks on ephemeral messages arrive in `on_callback_query`.
- **AI compose**: rewrite, proofread, translate or emojify texts with `compose_text_with_ai`, manage built-in and custom
  tones, and pass a tone to `translate_message_text`.
- **Rich messages**: send and edit messages with headings, lists, tables and formulas from HTML or Markdown, translate
  or compose them with AI, read them from `Message.rich_message`, and send them as inline results.
- **Polls**: new `send_poll` options (revoting, shuffled options, results hidden until closed, options added by users,
  members-only and country limits), adding and deleting options, unread votes and `MessagesFilter.POLL`.
- **Bots**: create managed bots and manage their tokens and access, guard new members of a group with
  `answer_chat_join_query` and `set_chat_join_requests`, and answer guest chat queries with `on_guest_chat_query`.
- Web browser settings, removing the reactions of a chat member, the messages of a user's personal channel, and new
  service messages for communities, managed bots and poll options.

### Bug fixes

- Requests with an empty list in an optional field were malformed, which could make Telegram reject them.
- Texts proofread by AI couldn't be parsed.
- `on_purchased_paid_media` crashed when used, and to-do completion messages had no service type.

- Methods that failed on every call now work:
  - all forum topic methods (`create_forum_topic`, `edit_forum_topic`, `close_forum_topic`, `get_forum_topics`, ...)
  - `transfer_chat_ownership`
  - `delete_scheduled_messages`
  - `update_color` for your own profile
  - `set_gift_resale_price`
  - `get_chat_gifts`, `get_chat_gifts_count` and `get_business_account_gifts`
- `send_media_group`, `copy_media_group` and `send_paid_media` sent the messages but then crashed instead of
  returning them.
- Inline buttons with a `login_url` raised an error when sent.
- Parsing no longer crashes on Stars transactions (including Fragment and App Store sources), gifted Premium and gift
  codes, business bot connections, shipping addresses, solid color and gradient wallpapers, saved gifts and Stars
  status.
- Fixed values that were always empty: the link returned by `export_folder_link`, chat wallpaper flags, story view
  counts and chat theme emoji.

### Behavior changes

- `join_chat` returns `None` when the join must first be approved by the chat's guard bot.
- `delete_scheduled_messages` returns the IDs of the messages Telegram reports as deleted.
- `transfer_chat_ownership` also works for basic groups, not only supergroups and channels.
- The app version shown in Telegram's active sessions list is now `Hawkgram x.y.z`.

### Project

- Renamed to Hawkgram and published as `hawkgram`; the `pyrogram` import name is unchanged.
- License headers name Hawkgram and Lone Hawk. All original copyright notices are kept, and the license is still
  LGPL-3.0-or-later.
- Removed Pyrofork links, the funding file and the deployment to Pyrofork's documentation site.
- `.gitignore` no longer excludes the documentation sources, the unused `MANIFEST.in` is gone, and the docs no longer
  reference missing logo files.
- All tests pass.
