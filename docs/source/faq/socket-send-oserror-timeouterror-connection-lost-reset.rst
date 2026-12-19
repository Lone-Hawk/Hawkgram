socket.send(), OSError(), TimeoutError(), Connection lost/reset
===============================================================

If you get any of these errors chances are you ended up with a slow or inconsistent network connection.
Another reason could be because you are blocking the event loop for too long.

Hawkgram connects again by itself and sends the requests that were lost again, so a single error in the log is no reason
to worry. Payments are the exception: they are never sent again automatically, because they may have been carried out.

You can consider the following:

- Use Hawkgram asynchronously in its intended way.
- Use shorter non-asynchronous processing loops.
- Use ``asyncio.sleep()`` instead of ``time.sleep()``.
- Use a stable network connection.
