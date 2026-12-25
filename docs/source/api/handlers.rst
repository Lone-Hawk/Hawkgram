Update Handlers
===============

Handlers are used to instruct Hawkgram about which kind of updates you'd like to handle with your callback functions.
For a much more convenient way of registering callback functions have a look at :doc:`Decorators <decorators>` instead.

.. code-block:: python

    from pyrogram import Client
    from pyrogram.handlers import MessageHandler

    app = Client("my_account")


    def dump(client, message):
        print(message)


    app.add_handler(MessageHandler(dump))

    app.run()

.. contents:: Contents
    :backlinks: none
    :depth: 1
    :local:

-----

.. currentmodule:: pyrogram.handlers

Index
-----

.. hlist::
    :columns: 3

    - :class:`BotBusinessConnectHandler`
    - :class:`MessageHandler`
    - :class:`BotBusinessMessageHandler`
    - :class:`EditedMessageHandler`
    - :class:`EditedBotBusinessMessageHandler`
    - :class:`DeletedMessagesHandler`
    - :class:`DeletedBotBusinessMessagesHandler`
    - :class:`CallbackQueryHandler`
    - :class:`PreCheckoutQueryHandler`
    - :class:`ShippingQueryHandler`
    - :class:`MessageReactionUpdatedHandler`
    - :class:`MessageReactionCountUpdatedHandler`
    - :class:`InlineQueryHandler`
    - :class:`ChosenInlineResultHandler`
    - :class:`ChatMemberUpdatedHandler`
    - :class:`UserStatusHandler`
    - :class:`StoryHandler`
    - :class:`PollHandler`
    - :class:`PurchasedPaidMediaHandler`
    - :class:`EphemeralMessageHandler`
    - :class:`EditedEphemeralMessageHandler`
    - :class:`DeletedEphemeralMessagesHandler`
    - :class:`GuestChatQueryHandler`
    - :class:`ManagedBotUpdatedHandler`
    - :class:`WidgetQueryHandler`
    - :class:`WidgetDataUpdatedHandler`
    - :class:`DisconnectHandler`
    - :class:`RawUpdateHandler`
    - :class:`ErrorHandler`

-----

Details
-------

.. Handlers
.. autoclass:: BotBusinessConnectHandler()
.. autoclass:: MessageHandler()
.. autoclass:: BotBusinessMessageHandler()
.. autoclass:: EditedMessageHandler()
.. autoclass:: EditedBotBusinessMessageHandler()
.. autoclass:: DeletedMessagesHandler()
.. autoclass:: DeletedBotBusinessMessagesHandler()
.. autoclass:: CallbackQueryHandler()
.. autoclass:: ShippingQueryHandler()
.. autoclass:: PreCheckoutQueryHandler()
.. autoclass:: MessageReactionUpdatedHandler()
.. autoclass:: MessageReactionCountUpdatedHandler()
.. autoclass:: InlineQueryHandler()
.. autoclass:: ChosenInlineResultHandler()
.. autoclass:: ChatMemberUpdatedHandler()
.. autoclass:: UserStatusHandler()
.. autoclass:: StoryHandler()
.. autoclass:: PollHandler()
.. autoclass:: PurchasedPaidMediaHandler()
.. autoclass:: EphemeralMessageHandler()
.. autoclass:: EditedEphemeralMessageHandler()
.. autoclass:: DeletedEphemeralMessagesHandler()
.. autoclass:: GuestChatQueryHandler()
.. autoclass:: ManagedBotUpdatedHandler()
.. autoclass:: WidgetQueryHandler()
.. autoclass:: WidgetDataUpdatedHandler()
.. autoclass:: DisconnectHandler()
.. autoclass:: RawUpdateHandler()
.. autoclass:: ErrorHandler()
