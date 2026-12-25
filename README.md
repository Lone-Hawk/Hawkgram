<p align="center">
    <b>Telegram MTProto API Framework for Python</b>
    <br>
    <a href="https://github.com/Lone-Hawk/Hawkgram">
        Source
    </a>
    •
    <a href="https://github.com/Lone-Hawk/Hawkgram/issues">
        Issues
    </a>
</p>

## Hawkgram

> Elegant, modern and asynchronous Telegram MTProto API framework in Python for users and bots

``` python
from pyrogram import Client, filters

app = Client("my_account")


@app.on_message(filters.private)
async def hello(client, message):
    await message.reply("Hello from Hawkgram!")


app.run()
```

**Hawkgram** is a modern, elegant and asynchronous MTProto API
framework. It enables you to easily interact with the main Telegram API through a user account (custom client) or a bot
identity (bot API alternative) using Python.

### What's different from Pyrofork

Hawkgram is a maintained fork of Pyrofork 2.3.69. Code written for Pyrofork runs unchanged (same `pyrogram` import
name), and gets:

1. **The current Telegram API.** Layer 237 instead of 223, with high-level methods for the new features:
   communities, ephemeral messages, rich messages, AI compose, HTML widgets and more.
2. **Security fixes.** Downloads named by other users can't escape their folder or replace your files, session files
   are private to their owner, incoming data is checked before it's trusted, the key exchange uses Telegram's current
   encryption, user text can't inject HTML or Markdown when a bot sends it back, and logs hold no secrets.
3. **Nothing sent or paid twice.** Payments are never retried automatically, gift and payment methods only spend the
   Stars you allow, subscriptions need your consent, and you can give a message your own ID so that a retried send can't
   post it twice.
4. **Much faster file transfers.** Big uploads and downloads use many connections at once (one benchmark went from
   about 4 to 19 MiB/s), flood waits no longer fail a transfer, and a broken download is never saved as complete.
5. **Bots that keep running.** Lost connections and missed updates are recovered, open conversations don't block other
   users, and a flood of updates can't use up all memory. Forum topics, business accounts, media albums, restricting
   members and Python 3.14's event loops work, among dozens of other fixes.

The details are in the [changelog](https://github.com/Lone-Hawk/Hawkgram/blob/main/CHANGELOG.md).

### Key Features

- **Ready**: Install Hawkgram with pip and start building your applications right away.
- **Easy**: Makes the Telegram API simple and intuitive, while still allowing advanced usages.
- **Elegant**: Low-level details are abstracted and re-presented in a more convenient way.
- **Fast**: Boosted up by [TgCrypto](https://github.com/pyrogram/tgcrypto), a high-performance cryptography library written in C.  
- **Type-hinted**: Types and methods are all type-hinted, enabling excellent editor support.
- **Async**: Fully asynchronous (also usable synchronously if wanted, for convenience).
- **Powerful**: Full access to Telegram's API to execute any official client action and more.

### Telegram API layer

<!-- Update this section with every Telegram API layer update: the layer number and what the new layer adds. -->

Hawkgram supports **Telegram API layer 237**. Every type and method of the layer is available through `pyrogram.raw`.
Layer 237 adds:

- **HTML widgets** (high-level): bots send small HTML apps as messages and get queries from them (`send_widget`,
  `on_widget_query`, `edit_message_widget_data`), and show one instead of their profile (`edit_bot_profile_widget_data`).
  `on_widget_data_updated` follows changes of their data.

And, through `pyrogram.raw` for now:

- **TON wallet**: wallet state, transfers, transactions, NFTs, staking and TON Connect sessions (`wallet.*`, `toncenter.*`).
- **On-chain gifts**: buying, selling and offers for gifts on the blockchain, deposits and withdrawals, currency rates
  and on-ramp quotes (`payments.buyStarGiftOnchain`, `payments.sendStarGiftOnchainOffer`, `payments.getOnrampQuote`, ...).
- **Feed**: the channel feed and "For You" posts, with likes, hidden channels and interest categories (`feed.*`).
- **SIM binding**: tying an account to its SIM card (`account.requestSimBind`, `account.getSimBindState`, ...).
- **More**: share themes, extra bot usernames (`bots.addUsername`), no-paid-messages tokens, an AI style per chat
  (`aicompose.setChatStyle`), audio file transcription (`messages.transcribeAudioFile`), forum topics in dialogs and
  differences, and the TON address entity and rich text.

Features from earlier layers have high-level methods too:

- **Communities**: groups of supergroups, channels and bots (`create_community`, `get_joined_communities`, ...).
- **Ephemeral messages**: messages only one user of a chat sees (`send_ephemeral_message`, `on_ephemeral_message`).
- **Rich messages**: headings, lists, tables and formulas from HTML or Markdown, or built from blocks with
  photos, videos, files, tables, collages, maps, collapsible sections and buttons (`send_rich_message`, `RichPhoto`,
  `RichTable`, `RichButtonRow`), also as ephemeral messages and live drafts.
- **AI compose**: rewrite, proofread, translate or emojify text, with your own tones (`compose_text_with_ai`).
- **Polls**: revoting, shuffled options, results hidden until closed and options added by users (`send_poll`).
- **Bots**: managed bots (`create_managed_bot`), guard bots for joins (`answer_chat_join_query`) and guest chat queries
  (`answer_guest_chat_query`).

### Installing

``` bash
pip3 install hawkgram
```

Hawkgram keeps the `pyrogram` import name, so existing code keeps working unchanged.

### Changelog

What changed in each release is in [CHANGELOG.md](https://github.com/Lone-Hawk/Hawkgram/blob/main/CHANGELOG.md).

### Credits

Hawkgram is developed by Lone Hawk. It is based on Pyrofork by Mayuri-Chan, which is itself a fork of Pyrogram by Dan.
