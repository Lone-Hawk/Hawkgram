How to avoid Flood Waits?
=========================

Slow things down and make less requests. Moreover, exact limits are unknown and can change anytime based on normal
usages.

When a flood wait happens the server will tell you how much time to wait before continuing.
The following shows how to catch the exception in your code and wait the required seconds.

.. code-block:: python

  import asyncio
  from pyrogram.errors import FloodWait

  ...
      try:
          ...  # Your code
      except FloodWait as e:
          await asyncio.sleep(e.value)  # Wait "value" seconds before continuing
  ...


Uploads and downloads
---------------------

Uploads and downloads handle flood waits themselves. A part (or chunk) that gets a flood wait of up to 5 minutes
waits it out and is sent again, up to 16 times, while the other parts pause with it. Bots and users without premium
are also paced to a number of requests per second (``Client.TRANSFER_RATES``): the pace slows down after a flood wait
and speeds back up while parts go through. A longer flood wait is raised, and a transfer during which nothing went
through for 15 minutes ends with ``TimeoutError``.

If you still get flood waits, use fewer connections with the ``upload_connections`` and ``download_connections``
parameters of :obj:`~pyrogram.Client`.

More info about error handling can be found :doc:`here <../start/errors>`.
