Code hangs when calling stop, restart, add/remove_handler
=========================================================

Up to Hawkgram 1.8.1, a handler that called ``.stop()`` or ``.restart()`` without ``block=False`` waited for itself and
never finished. This doesn't happen any more: since 1.9.0 a handler can call them like any other method.

.. code-block:: python

    @app.on_message(filters.command("stop") & filters.me)
    async def stop(client, message):
        await message.reply("Bye!")
        await client.stop()

Some things to know:

- ``.stop()`` lets the other running handlers finish first, for at most 30 seconds. Handlers that only wait for an answer,
  for example with ``ask``, get an ``asyncio.CancelledError`` instead, because nobody can answer them any more.
- ``.add_handler()`` and ``.remove_handler()`` return immediately. The change is made as soon as no handler is running;
  handlers that only wait for an answer don't count.
- ``.stop()`` removes the handlers. After ``.restart()``, or stopping and starting the same client, add them again.
  Handlers from :doc:`plugins <../topics/smart-plugins>` are loaded again for you.
