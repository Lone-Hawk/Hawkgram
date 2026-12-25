bot_keyboards
=============

This example will show you how to send normal and inline keyboards (as bot).

You must log-in as a regular bot in order to send keyboards (use the token from @BotFather).
Any attempt in sending keyboards with a user account will be simply ignored by the server.

send_message() is used as example, but a keyboard can be sent with any other send_* methods,
like send_audio(), send_document(), send_location(), etc...

.. code-block:: python

    from pyrogram import Client
    from pyrogram.types import (ReplyKeyboardMarkup, InlineKeyboardMarkup,
                                InlineKeyboardButton)

    # Create a client using your bot token
    app = Client("my_bot", bot_token="123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11")


    async def main():
        async with app:
            await app.send_message(
                "me",  # Edit this
                "This is a ReplyKeyboardMarkup example",
                reply_markup=ReplyKeyboardMarkup(
                    [
                        ["A", "B", "C", "D"],  # First row
                        ["E", "F", "G"],  # Second row
                        ["H", "I"],  # Third row
                        ["J"]  # Fourth row
                    ],
                    resize_keyboard=True  # Make the keyboard smaller
                )
            )

            await app.send_message(
                "me",  # Edit this
                "This is a InlineKeyboardMarkup example",
                reply_markup=InlineKeyboardMarkup(
                    [
                        [  # First row
                            InlineKeyboardButton(  # Generates a callback query when pressed
                                "Button",
                                callback_data="data"
                            ),
                            InlineKeyboardButton(  # Opens a web URL
                                "URL",
                                url="https://example.com"
                            ),
                        ],
                        [  # Second row
                            InlineKeyboardButton(  # Opens the inline interface
                                "Choose chat",
                                switch_inline_query="pyrogram"
                            ),
                            InlineKeyboardButton(  # Opens the inline interface in the current chat
                                "Inline here",
                                switch_inline_query_current_chat="pyrogram"
                            )
                        ]
                    ]
                )
            )


    app.run(main())

Other kinds of buttons
----------------------

Buttons can also have a color and a custom emoji, do nothing, or ask the user for something. Buttons that ask for
something only work in private chats.

.. code-block:: python

    from pyrogram import enums
    from pyrogram.types import (InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, KeyboardButtonPollType,
                                ReplyKeyboardMarkup, RequestPeerTypeManagedBot, RequestPeerTypeUser)

    inline_keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("Delete", callback_data="delete", style=enums.ButtonStyle.DANGER)],
        [InlineKeyboardButton("Sold out", disabled=True)]  # Does nothing
    ])

    reply_keyboard = ReplyKeyboardMarkup([
        [KeyboardButton("Yes", style=enums.ButtonStyle.SUCCESS)],
        [KeyboardButton("Create a quiz", request_poll=KeyboardButtonPollType(enums.PollType.QUIZ))],
        [KeyboardButton("Choose a friend", request_user=RequestPeerTypeUser(button_id=1))],
        [KeyboardButton("Create a bot", request_managed_bot=RequestPeerTypeManagedBot(
            button_id=2, suggested_name="My helper"))]
    ])

To let a Mini App show a button that asks for a user, a chat or a new bot, store it with
:meth:`~pyrogram.Client.save_prepared_keyboard_button`.
