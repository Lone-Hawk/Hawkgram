Client started, but nothing happens
===================================

A possible cause might be network issues, either yours or Telegram's. To check this, add the following code at
the top of your script and run it again. You should see some error mentioning a socket timeout or an unreachable
network:

.. code-block:: python

    import logging
    logging.basicConfig(level=logging.INFO)

If the client can't connect, it keeps trying, with up to 15 seconds between attempts, and the log says why. If Telegram
refuses the client, for example because of a wrong ``api_id``, ``start()`` raises the error.

Other possible causes:

- **The session was deleted.** The log then says ``Auth key not found``, and your
  :meth:`~pyrogram.Client.on_disconnect` handler is called. Delete the session file and log in again.
- **All workers are busy.** See :ref:`workers-and-waiting-updates`.
- **The updates are from before the start.** They are skipped, unless you pass ``skip_updates=False`` to the
  :obj:`~pyrogram.Client`.
