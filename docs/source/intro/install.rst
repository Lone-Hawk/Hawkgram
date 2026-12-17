Install Guide
=============

Hawkgram requires Python 3.10 or newer, and is tested on Python 3.10 to 3.14 on Linux and macOS.
We recommend using the latest versions of both Python 3 and pip.

.. contents:: Contents
    :backlinks: none
    :depth: 1
    :local:

-----

Install Hawkgram
----------------

-   The easiest way to install and upgrade Hawkgram to its latest stable version is by using **pip**:

    .. code-block:: text

        $ pip3 install -U hawkgram

-   or, with the :doc:`speedups <../topics/speedups>` (TgCrypto and uvloop) as extra requirements (recommended):

    .. code-block:: text

        $ pip3 install -U "hawkgram[speedup]"

Bleeding Edge
-------------

You can install the development version from the git ``main`` branch using this command:

.. code-block:: text

    $ pip3 install -U https://github.com/Lone-Hawk/Hawkgram/archive/main.zip

Verifying
---------

To verify that Hawkgram is correctly installed, open a Python shell and import it.
If no error shows up you are good to go.

.. parsed-literal::

    >>> import pyrogram
    >>> pyrogram.__version__
    'x.y.z'
