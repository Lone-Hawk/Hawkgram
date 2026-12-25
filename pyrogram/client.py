#  Hawkgram - Telegram MTProto API Client Library for Python
#  Copyright (C) 2017-present Dan <https://github.com/delivrance>
#  Copyright (C) 2022-present Mayuri-Chan <https://github.com/Mayuri-Chan>
#  Copyright (C) 2026-present Lone Hawk <https://github.com/Lone-Hawk>
#
#  This file is part of Hawkgram.
#
#  Hawkgram is free software: you can redistribute it and/or modify
#  it under the terms of the GNU Lesser General Public License as published
#  by the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  Hawkgram is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU Lesser General Public License for more details.
#
#  You should have received a copy of the GNU Lesser General Public License
#  along with Hawkgram.  If not, see <http://www.gnu.org/licenses/>.

import asyncio
import functools
import inspect
import logging
import math
import os
import platform
import re
import sys
from concurrent.futures.thread import ThreadPoolExecutor
from contextlib import aclosing
from datetime import datetime, timedelta
from hashlib import sha256
from importlib import import_module
from io import StringIO, BytesIO
from mimetypes import MimeTypes
from pathlib import Path
from typing import Union, List, Optional, Callable, AsyncGenerator, Tuple

import pyrogram
from pyrogram import __version__, __license__
from pyrogram import enums
from pyrogram import raw
from pyrogram import types
from pyrogram import utils
from pyrogram.crypto import aes
from pyrogram.errors import CDNFileHashMismatch
from pyrogram.errors import (
    SessionPasswordNeeded, AuthBytesInvalid,
    ChannelPrivate,
    BadRequest, ChannelInvalid, PeerIdInvalid, PersistentTimestampInvalid, RPCError
)
from pyrogram.handlers.handler import Handler
from pyrogram.methods import Methods
from pyrogram.session import Auth, Session
from pyrogram.storage import FileStorage, MemoryStorage, Storage, MONGO_AVAIL
from pyrogram.types import User
from pyrogram.utils import ainput
from .connection import Connection
from .connection.transport import TCPAbridged
from .dispatcher import Dispatcher
from .file_id import FileId, FileType, ThumbnailSource
from .file_io import PartFile
from .transfers import AdaptiveRateLimiter, ParallelDownload, PartSender, ReadAheadBudget
from .mime_types import mime_types
from .parser import Parser

log = logging.getLogger(__name__)

if MONGO_AVAIL:
    from pyrogram.storage import MongoStorage


class Client(Methods):
    """Hawkgram Client, the main means for interacting with Telegram.

    Parameters:
        name (``str``):
            A name for the client, e.g.: "my_account".

        api_id (``int`` | ``str``, *optional*):
            The *api_id* part of the Telegram API key, as integer or string.
            E.g.: 12345 or "12345".

        api_hash (``str``, *optional*):
            The *api_hash* part of the Telegram API key, as string.
            E.g.: "0123456789abcdef0123456789abcdef".

        app_version (``str``, *optional*):
            Application version.
            Defaults to "Hawkgram x.y.z".

        device_model (``str``, *optional*):
            Device model.
            Defaults to *platform.python_implementation() + " " + platform.python_version()*.

        system_version (``str``, *optional*):
            Operating System version.
            Defaults to *platform.system() + " " + platform.release()*.

        lang_code (``str``, *optional*):
            Code of the language used on the client, in ISO 639-1 standard.
            Defaults to "en".

        ipv6 (``bool``, *optional*):
            Pass True to connect to Telegram using IPv6.
            Defaults to False (IPv4).

        alt_port (``bool``, *optional*):
            Pass True to connect to Telegram using alternative port (5222).
            Defaults to False (443).

        proxy (``dict``, *optional*):
            The Proxy settings as dict.
            E.g.: *dict(scheme="socks5", hostname="11.22.33.44", port=1234, username="user", password="pass")*.
            The *username* and *password* can be omitted if the proxy doesn't require authorization.

        test_mode (``bool``, *optional*):
            Enable or disable login to the test servers.
            Only applicable for new sessions and will be ignored in case previously created sessions are loaded.
            Defaults to False.

        bot_token (``str``, *optional*):
            Pass the Bot API token to create a bot session, e.g.: "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
            Only applicable for new sessions.

        session_string (``str``, *optional*):
            Pass a session string to load the session in-memory.
            Implies ``in_memory=True``.

        use_qrcode (``bool``, *optional*):
            Pass True to login using a QR code.

        in_memory (``bool``, *optional*):
            Pass True to start an in-memory session that will be discarded as soon as the client stops.
            In order to reconnect again using an in-memory session without having to login again, you can use
            :meth:`~pyrogram.Client.export_session_string` before stopping the client to get a session string you can
            pass to the ``session_string`` parameter.
            Defaults to False.

        mongodb (``dict``, *optional*):
            Mongodb config as dict, e.g.: *dict(connection=async_pymongo.AsyncClient("mongodb://..."), remove_peers=False)*.
            Only applicable for new sessions.

        storage (:obj:`~pyrogram.storage.Storage`, *optional*):
            Custom session storage.

        phone_number (``str``, *optional*):
            Pass the phone number as string (with the Country Code prefix included) to avoid entering it manually.
            Only applicable for new sessions.

        phone_code (``str``, *optional*):
            Pass the phone code as string (for test numbers only) to avoid entering it manually.
            Only applicable for new sessions.

        password (``str``, *optional*):
            Pass the Two-Step Verification password as string (if required) to avoid entering it manually.
            Only applicable for new sessions.

        workers (``int``, *optional*):
            Number of maximum concurrent workers for handling incoming updates.
            Defaults to ``min(32, os.cpu_count() + 4)``.

        workdir (``str``, *optional*):
            Define a custom working directory.
            The working directory is the location in the filesystem where Hawkgram will store the session files.
            Defaults to the parent directory of the main script.

        plugins (``dict``, *optional*):
            Smart Plugins settings as dict, e.g.: *dict(root="plugins")*.

        parse_mode (:obj:`~pyrogram.enums.ParseMode`, *optional*):
            Set the global parse mode of the client. By default, texts are parsed using both Markdown and HTML styles.
            You can combine both syntaxes together.

        no_updates (``bool``, *optional*):
            Pass True to disable incoming updates.
            When updates are disabled the client can't receive messages or other updates.
            Useful for batch programs that don't need to deal with updates.
            Defaults to False (updates enabled and received).

        skip_updates (``bool``, *optional*):
            Pass True to skip pending updates that arrived while the client was offline.
            Defaults to True.

        takeout (``bool``, *optional*):
            Pass True to let the client use a takeout session instead of a normal one, implies *no_updates=True*.
            Useful for exporting Telegram data. Methods invoked inside a takeout session (such as get_chat_history,
            download_media, ...) are less prone to throw FloodWait exceptions.
            Only available for users, bots will ignore this parameter.
            Defaults to False (normal session).

        sleep_threshold (``int``, *optional*):
            Set a sleep threshold for flood wait exceptions happening globally in this client instance, below which any
            request that raises a flood wait will be automatically invoked again after sleeping for the required amount
            of time. Flood wait exceptions requiring higher waiting times will be raised.
            Defaults to 10 seconds.

        hide_password (``bool``, *optional*):
            Pass True to hide the password when typing it during the login.
            Defaults to False, because ``getpass`` (the library used) is known to be problematic in some
            terminal environments.

        max_concurrent_transmissions (``bool``, *optional*):
            Set the maximum amount of concurrent transmissions (uploads & downloads).
            A value that is too high may result in network related issues.
            Defaults to 1.

        max_message_cache_size (``int``, *optional*):
            Set the maximum size of the message cache.
            Defaults to 10000.

        max_business_user_connection_cache_size (``int``, *optional*):
            Set the maximum size of the message cache.
            Defaults to 10000.

        client_platform (:obj:`~pyrogram.enums.ClientPlatform`, *optional*):
            The platform where this client is running.
            Defaults to 'other'

        progress_interval (``float``, *optional*):
            Call the progress callbacks of uploads and downloads at most once every this many seconds; the first and
            the last chunk are always reported. Useful when the callback edits a message, which Telegram rate limits.
            Defaults to None: called for every chunk.

        upload_connections (``int``, *optional*):
            Number of connections a big upload (over 10 MB) is sent over. Each connection carries two parts at a time
            and tops out at a few MiB/s, so more of them make uploads faster, especially far from the account's
            datacenter. They are opened by the first big upload and kept for the next ones (see
            *media_session_idle_timeout*).
            A value that is too high may result in flood waits or dropped connections.
            Defaults to None: 8 for bots, 12 for users and 14 for premium users.

        download_connections (``int``, *optional*):
            Number of connections a download whose size is known is fetched over, in chunks of 1 MiB. Each connection
            carries three chunks at a time (four for premium users). Chunks downloaded to disk are written straight to
            their place in the file; in-memory downloads and :meth:`~pyrogram.Client.stream_media` get them in order,
            with at most 64 MiB of chunks fetched ahead (shared by all of them). A chunk that fails, or is shorter than
            the file's size says, fails the download.
            Defaults to None: 5, or 6 for premium users.

        media_session_idle_timeout (``float``, *optional*):
            Close connections for uploads and downloads that haven't been used for this many seconds. The next transfer
            opens them again, without a new login. Pass None to keep them open until the client stops.
            Defaults to 600 (10 minutes).

        max_queued_updates (``int``, *optional*):
            Number of updates that can wait for a free worker. When updates come in faster than your handlers finish,
            new ones are dropped, with a warning in the log, once this many are waiting: the program would run out of
            memory otherwise. 20,000 updates take about 60 MB. Pass None for no limit.
            Defaults to 20000.
    """

    APP_VERSION = f"Hawkgram {__version__}"
    DEVICE_MODEL = f"{platform.python_implementation()} {platform.python_version()}"
    SYSTEM_VERSION = f"{platform.system()} {platform.release()}"

    LANG_CODE = "en"
    LANG_PACK = ""
    SYSTEM_LANG_CODE = "en-US"

    PARENT_DIR = Path(sys.argv[0]).parent

    INVITE_LINK_RE = re.compile(r"^(?:https?://)?(?:www\.)?(?:t(?:elegram)?\.(?:org|me|dog)/(?:joinchat/|\+))([\w-]+)$")
    UPGRADED_GIFT_RE = re.compile(r"^(?:https?://)?(?:www\.)?(?:t(?:elegram)?\.(?:org|me|dog)/(?:nft/|\+))([\w-]+)$")
    WORKERS = min(32, (os.cpu_count() or 0) + 4)  # os.cpu_count() can be None
    WORKDIR = PARENT_DIR

    # Interval of seconds in which the updates watchdog will kick in
    UPDATES_WATCHDOG_INTERVAL = 15 * 60

    MAX_CONCURRENT_TRANSMISSIONS = 1
    UPLOAD_CONNECTIONS = None
    DOWNLOAD_CONNECTIONS = None
    MEDIA_SESSION_IDLE_TIMEOUT = 10 * 60
    MAX_QUEUED_UPDATES = 20000
    # More than there are workers: each open conversation of a handler that is a normal function keeps a thread, and the
    # answers may need another one
    MAX_HANDLER_THREADS = 1000
    # Idle media sessions are looked for every this many seconds, or more often for a shorter timeout
    MEDIA_SESSION_CHECK_INTERVAL = 60

    # Requests per second for the parts of uploads (512 KiB each) and the chunks of downloads (1 MiB each) of bots
    # and users without premium; premium users are not paced. After a flood wait the rate is halved, then it grows
    # back while parts go through (see pyrogram.transfers.AdaptiveRateLimiter).
    TRANSFER_RATES = {
        "upload": {"bot": 40, "user": 30},
        "download": {"bot": 40, "user": 20},
    }
    # Chunks of in-memory downloads and streams fetched ahead of the one being read, in bytes, shared by all of them
    READ_AHEAD_BUDGET = 64 * 1024 * 1024
    MAX_CACHE_SIZE = 10000

    mimetypes = MimeTypes()
    mimetypes.readfp(StringIO(mime_types))

    def __init__(
        self,
        name: str,
        api_id: Optional[Union[int, str]] = None,
        api_hash: Optional[str] = None,
        app_version: str = APP_VERSION,
        device_model: str = DEVICE_MODEL,
        system_version: str = SYSTEM_VERSION,
        system_lang_code: str = SYSTEM_LANG_CODE,
        lang_code: str = LANG_CODE,
        lang_pack: str = LANG_PACK,
        ipv6: Optional[bool] = False,
        alt_port: Optional[bool] = False,
        proxy: Optional[dict] = None,
        test_mode: Optional[bool] = False,
        bot_token: Optional[str] = None,
        session_string: Optional[str] = None,
        use_qrcode: Optional[bool] = False,
        in_memory: Optional[bool] = None,
        mongodb: Optional[dict] = None,
        storage: Optional[Storage] = None,
        phone_number: Optional[str] = None,
        phone_code: Optional[str] = None,
        password: Optional[str] = None,
        workers: int = WORKERS,
        workdir: Union[str, Path] = WORKDIR,
        plugins: Optional[dict] = None,
        parse_mode: "enums.ParseMode" = enums.ParseMode.DEFAULT,
        no_updates: Optional[bool] = None,
        skip_updates: bool = True,
        takeout: bool = None,
        sleep_threshold: int = Session.SLEEP_THRESHOLD,
        hide_password: Optional[bool] = True,
        max_concurrent_transmissions: int = MAX_CONCURRENT_TRANSMISSIONS,
        client_platform: "enums.ClientPlatform" = enums.ClientPlatform.OTHER,
        max_message_cache_size: int = MAX_CACHE_SIZE,
        max_business_user_connection_cache_size: int = MAX_CACHE_SIZE,
        progress_interval: Optional[float] = None,
        upload_connections: Optional[int] = UPLOAD_CONNECTIONS,
        download_connections: Optional[int] = DOWNLOAD_CONNECTIONS,
        media_session_idle_timeout: Optional[float] = MEDIA_SESSION_IDLE_TIMEOUT,
        max_queued_updates: Optional[int] = MAX_QUEUED_UPDATES
    ):
        super().__init__()

        self.name = name
        self.api_id = int(api_id) if api_id else None
        self.api_hash = api_hash
        self.app_version = app_version
        self.device_model = device_model
        self.system_version = system_version
        self.system_lang_code = system_lang_code.lower()
        self.lang_code = lang_code.lower()
        self.lang_pack = lang_pack.lower()
        self.ipv6 = ipv6
        self.alt_port = alt_port
        self.proxy = proxy
        self.test_mode = test_mode
        self.bot_token = bot_token
        self.session_string = session_string
        self.use_qrcode = use_qrcode
        self.in_memory = in_memory
        self.mongodb = mongodb
        self.phone_number = phone_number
        self.phone_code = phone_code
        self.password = password
        self.workers = workers
        self.workdir = Path(workdir)
        self.plugins = plugins
        self.parse_mode = parse_mode
        self.no_updates = no_updates
        self.skip_updates = skip_updates
        self.takeout = takeout
        self.sleep_threshold = sleep_threshold
        self.hide_password = hide_password
        self.max_concurrent_transmissions = max_concurrent_transmissions
        # Checked here, so a wrong value fails at once instead of at the first transfer
        self.progress_interval = utils.ProgressThrottle(progress_interval).interval

        for parameter, value in (("upload_connections", upload_connections),
                                 ("download_connections", download_connections),
                                 ("max_queued_updates", max_queued_updates)):
            if value is not None and value < 1:
                raise ValueError(f"{parameter} must be None or at least 1")

        if media_session_idle_timeout is not None and media_session_idle_timeout <= 0:
            raise ValueError("media_session_idle_timeout must be None or more than 0")

        self.media_session_idle_timeout = media_session_idle_timeout
        self.max_queued_updates = max_queued_updates
        self.upload_connections = upload_connections
        self.download_connections = download_connections
        self.client_platform = client_platform
        self.max_message_cache_size = max_message_cache_size
        self.max_message_cache_size = max_message_cache_size
        self.max_business_user_connection_cache_size = max_business_user_connection_cache_size

        self.executor = ThreadPoolExecutor(self.workers, thread_name_prefix="Handler")
        # For handlers that are normal functions (see pyrogram.handler_threads). Threads are only started when needed
        self.handler_executor = ThreadPoolExecutor(self.MAX_HANDLER_THREADS, thread_name_prefix="FunctionHandler")

        if storage:
            self.storage = storage
        elif self.session_string:
            self.storage = MemoryStorage(self.name, self.session_string)
        elif self.in_memory:
            self.storage = MemoryStorage(self.name)
        elif self.mongodb:
            if not MONGO_AVAIL:
                log.warning(
                    "pymongo is missing! "
                    "Using MemoryStorage as session storage"
                )
                self.storage = MemoryStorage(self.name)
            else:
                self.storage = MongoStorage(self.name, **self.mongodb)
        else:
            self.storage = FileStorage(self.name, self.workdir)

        self.connection_factory = Connection
        self.protocol_factory = TCPAbridged

        self.dispatcher = Dispatcher(self)

        self.rnd_id = utils.rnd_id

        self.parser = Parser(self)

        self.session = None

        self.media_sessions = {}
        self.media_sessions_lock = asyncio.Lock()
        self.idle_sessions_task = None
        self.idle_sessions_event = asyncio.Event()

        self.save_file_semaphore = asyncio.Semaphore(self.max_concurrent_transmissions)
        self.get_file_semaphore = asyncio.Semaphore(self.max_concurrent_transmissions)

        self.transfer_limiters = {}
        self.read_ahead_budget = ReadAheadBudget(self.READ_AHEAD_BUDGET)

        self.is_connected = None
        self.is_initialized = None

        self.takeout_id = None

        self.disconnect_handler = None

        self.me: Optional[User] = None

        self.message_cache = Cache(self.max_message_cache_size)
        self.business_user_connection_cache = Cache(self.max_business_user_connection_cache_size)

        # Sometimes, for some reason, the server will stop sending updates and will only respond to pings.
        # This watchdog will invoke updates.GetState in order to wake up the server and enable it sending updates again
        # after some idle time has been detected.
        self.updates_watchdog_task = None
        self.updates_watchdog_event = asyncio.Event()
        self.last_update_time = datetime.now()

        # Chat id (0 for everything but channels) -> pts, qts and date of the last update received in this run
        self.update_states = {}
        # Chat id -> the task that is fetching its missed updates
        self.gap_recoveries = {}

        self.listeners = {listener_type: [] for listener_type in pyrogram.enums.ListenerTypes}
        self.loop = utils.get_event_loop()

    def __enter__(self):
        return self.start()

    def __exit__(self, *args):
        try:
            self.stop()
        except ConnectionError:
            pass

    async def __aenter__(self):
        return await self.start()

    async def __aexit__(self, *args):
        try:
            await self.stop()
        except ConnectionError:
            pass

    async def updates_watchdog(self):
        while True:
            try:
                await asyncio.wait_for(self.updates_watchdog_event.wait(), self.UPDATES_WATCHDOG_INTERVAL)
            except asyncio.TimeoutError:
                pass
            else:
                break

            if datetime.now() - self.last_update_time > timedelta(seconds=self.UPDATES_WATCHDOG_INTERVAL):
                # An error (e.g. a connection lost for longer than the retries) used to end the watchdog for good
                try:
                    await self.invoke(raw.functions.updates.GetState())
                except Exception as e:
                    log.warning("Updates watchdog couldn't wake up the updates: %s", str(e) or repr(e))

    async def close_idle_media_sessions(self):
        """Close the connections of media sessions that aren't used any more.

        A big upload opens up to 14 of them, and a download from another DC a few more. They used to stay open, with a
        ping every few seconds each, until the client stopped.
        """
        timeout = self.media_session_idle_timeout

        while True:
            try:
                await asyncio.wait_for(
                    self.idle_sessions_event.wait(), min(timeout, self.MEDIA_SESSION_CHECK_INTERVAL)
                )
            except asyncio.TimeoutError:
                pass
            else:
                break

            for session in list(self.media_sessions.values()):
                if not session.is_idle(timeout):
                    continue

                try:
                    await session.suspend()
                except Exception as e:
                    log.exception("Unable to close an idle media session: %s", e)

    async def _wait_for_update_login_token(self):
        """
        Wait for an UpdateLoginToken update from Telegram.
        """
        while True:
            update, _, _ = await self.dispatcher.updates_queue.get()
            if isinstance(update, raw.types.UpdateLoginToken):
                break

    async def authorize(self) -> User:
        if self.bot_token:
            return await self.sign_in_bot(self.bot_token)

        print(f"Welcome to Hawkgram (version {__version__})")
        print(f"Hawkgram is free software and comes with ABSOLUTELY NO WARRANTY. Licensed\n"
              f"under the terms of the {__license__}.\n")
        if not self.use_qrcode:
            while True:
                try:   
                    if not self.phone_number:
                        while True:
                            print("Enter 'qrcode' if you want to login with qrcode.")
                            value = await ainput("Enter phone number or bot token: ")

                            if not value:
                                continue

                            if value.lower() == "qrcode":
                                self.use_qrcode = True
                                break

                            confirm = (await ainput(f'Is "{value}" correct? (y/N): ')).lower()

                            if confirm == "y":
                                break

                        if ":" in value:
                            self.bot_token = value
                            return await self.sign_in_bot(value)
                        else:
                            self.phone_number = value
                    if not self.use_qrcode:
                        sent_code = await self.send_code(self.phone_number)
                except BadRequest as e:
                    print(e.MESSAGE)
                    self.phone_number = None
                    self.bot_token = None
                else:
                    break
            if not self.use_qrcode:
                sent_code_descriptions = {
                    enums.SentCodeType.APP: "Telegram app",
                    enums.SentCodeType.SMS: "SMS",
                    enums.SentCodeType.CALL: "phone call",
                    enums.SentCodeType.FLASH_CALL: "phone flash call",
                    enums.SentCodeType.FRAGMENT_SMS: "Fragment SMS",
                    enums.SentCodeType.EMAIL_CODE: "email code"
                }

                print(f"The confirmation code has been sent via {sent_code_descriptions[sent_code.type]}")

        while True:
            if not self.use_qrcode and not self.phone_code:
                self.phone_code = await ainput("Enter confirmation code: ")

            try:
                if self.use_qrcode:
                    signed_in = await self.sign_in_qrcode()
                else:
                    signed_in = await self.sign_in(self.phone_number, sent_code.phone_code_hash, self.phone_code)
            except BadRequest as e:
                print(e.MESSAGE)
                self.phone_code = None
            except SessionPasswordNeeded as e:
                print(e.MESSAGE)

                while True:
                    print("Password hint: {}".format(await self.get_password_hint()))

                    if not self.password:
                        self.password = await ainput("Enter password (empty to recover): ", hide=self.hide_password)

                    try:
                        if not self.password:
                            confirm = await ainput("Confirm password recovery (y/n): ")

                            if confirm == "y":
                                email_pattern = await self.send_recovery_code()
                                print(f"The recovery code has been sent to {email_pattern}")

                                while True:
                                    recovery_code = await ainput("Enter recovery code: ")

                                    try:
                                        return await self.recover_password(recovery_code)
                                    except BadRequest as e:
                                        print(e.MESSAGE)
                                    except Exception as e:
                                        log.exception(e)
                                        raise
                            else:
                                self.password = None
                        else:
                            return await self.check_password(self.password)
                    except BadRequest as e:
                        print(e.MESSAGE)
                        self.password = None
            else:
                if self.use_qrcode and isinstance(signed_in, types.LoginToken):
                    time_out = signed_in.expires - datetime.timestamp(datetime.now())
                    try:
                        await asyncio.wait_for(self._wait_for_update_login_token(), timeout=time_out)
                    except asyncio.TimeoutError:
                        print("QR code expired, Requesting new Qr code...")
                    continue
                break

        if isinstance(signed_in, User):
            return signed_in

    def set_parse_mode(self, parse_mode: Optional["enums.ParseMode"]):
        """Set the parse mode to be used globally by the client.

        When setting the parse mode with this method, all other methods having a *parse_mode* parameter will follow the
        global value by default.

        Parameters:
            parse_mode (:obj:`~pyrogram.enums.ParseMode`):
                By default, texts are parsed using both Markdown and HTML styles.
                You can combine both syntaxes together.

        Example:
            .. code-block:: python

                from pyrogram import enums

                # Default combined mode: Markdown + HTML
                await app.send_message("me", "1. **markdown** and <i>html</i>")

                # Force Markdown-only, HTML is disabled
                app.set_parse_mode(enums.ParseMode.MARKDOWN)
                await app.send_message("me", "2. **markdown** and <i>html</i>")

                # Force HTML-only, Markdown is disabled
                app.set_parse_mode(enums.ParseMode.HTML)
                await app.send_message("me", "3. **markdown** and <i>html</i>")

                # Disable the parser completely
                app.set_parse_mode(enums.ParseMode.DISABLED)
                await app.send_message("me", "4. **markdown** and <i>html</i>")

                # Bring back the default combined mode
                app.set_parse_mode(enums.ParseMode.DEFAULT)
                await app.send_message("me", "5. **markdown** and <i>html</i>")
        """

        self.parse_mode = parse_mode

    async def fetch_peers(self, peers: List[Union[raw.types.User, raw.types.Chat, raw.types.Channel]]) -> bool:
        is_min = False
        parsed_peers = []
        usernames = []

        for peer in peers:
            if getattr(peer, "min", False):
                is_min = True
                continue

            username = None
            phone_number = None

            if isinstance(peer, raw.types.User):
                peer_id = peer.id
                access_hash = peer.access_hash
                username = (
                    peer.username.lower() if peer.username
                    else peer.usernames[0].username.lower() if peer.usernames
                    else None
                )
                if peer.usernames is not None and len(peer.usernames) > 1:
                    for uname in peer.usernames:
                        usernames.append((peer_id, uname.username.lower()))
                phone_number = peer.phone
                peer_type = "bot" if peer.bot else "user"
            elif isinstance(peer, (raw.types.Chat, raw.types.ChatForbidden)):
                peer_id = -peer.id
                access_hash = 0
                peer_type = "group"
            elif isinstance(peer, raw.types.Channel):
                peer_id = utils.get_channel_id(peer.id)
                access_hash = peer.access_hash
                username = (
                    peer.username.lower() if peer.username
                    else peer.usernames[0].username.lower() if peer.usernames
                    else None
                )
                if peer.usernames is not None and len(peer.usernames) > 1:
                    for uname in peer.usernames:
                        usernames.append((peer_id, uname.username.lower()))
                peer_type = "channel" if peer.broadcast else "supergroup"
            elif isinstance(peer, raw.types.ChannelForbidden):
                peer_id = utils.get_channel_id(peer.id)
                access_hash = peer.access_hash
                peer_type = "channel" if peer.broadcast else "supergroup"
            elif isinstance(peer, (raw.types.Community, raw.types.CommunityForbidden)):
                # Communities are addressed like channels (InputChannel / InputPeerChannel)
                if not peer.access_hash:
                    continue

                peer_id = utils.get_channel_id(peer.id)
                access_hash = peer.access_hash
                peer_type = "channel"
            else:
                continue

            parsed_peers.append((peer_id, access_hash, peer_type, username, phone_number))

        await self.storage.update_peers(parsed_peers)
        await self.storage.update_usernames(usernames)

        return is_min

    async def handle_updates(self, updates):
        self.last_update_time = datetime.now()

        if isinstance(updates, (raw.types.Updates, raw.types.UpdatesCombined)):
            is_min = any((
                await self.fetch_peers(updates.users),
                await self.fetch_peers(updates.chats),
            ))

            users = {u.id: u for u in updates.users}
            chats = {c.id: c for c in updates.chats}

            await self._save_update_states(updates)

            for update in updates.updates:
                channel_id = self._get_update_channel_id(update)
                pts = getattr(update, "pts", None)
                pts_count = getattr(update, "pts_count", None)

                if isinstance(update, raw.types.UpdateChannelTooLong):
                    log.info(update)

                if isinstance(update, raw.types.UpdateNewChannelMessage) and is_min:
                    message = update.message

                    if not isinstance(message, raw.types.MessageEmpty):
                        try:
                            diff = await self.invoke(
                                raw.functions.updates.GetChannelDifference(
                                    channel=await self.resolve_peer(utils.get_channel_id(channel_id)),
                                    filter=raw.types.ChannelMessagesFilter(
                                        ranges=[raw.types.MessageRange(
                                            min_id=update.message.id,
                                            max_id=update.message.id
                                        )]
                                    ),
                                    pts=pts - pts_count,
                                    limit=pts,
                                    force=False
                                )
                            )
                        except (RPCError, OSError) as e:
                            # Only the details of the sender or the chat are missing: this message, and the updates
                            # after it, must not be lost with them
                            log.info("Unable to fetch the details of a message: %s", str(e) or repr(e))
                        else:
                            if not isinstance(diff, raw.types.updates.ChannelDifferenceEmpty):
                                users.update({u.id: u for u in diff.users})
                                chats.update({c.id: c for c in diff.chats})

                self.dispatcher.queue_update(update, users, chats)
        elif isinstance(updates, (raw.types.UpdateShortMessage, raw.types.UpdateShortChatMessage)):
            await self._save_update_state(0, updates.pts, date=updates.date)

            diff = await self.invoke(
                raw.functions.updates.GetDifference(
                    pts=updates.pts - updates.pts_count,
                    date=updates.date,
                    qts=-1
                )
            )

            # DifferenceEmpty and DifferenceTooLong have neither messages nor updates (nor these attributes)
            new_messages = getattr(diff, "new_messages", None)
            other_updates = getattr(diff, "other_updates", None)

            if new_messages:
                self.dispatcher.queue_update(
                    raw.types.UpdateNewMessage(
                        message=new_messages[0],
                        pts=updates.pts,
                        pts_count=updates.pts_count
                    ),
                    {u.id: u for u in diff.users},
                    {c.id: c for c in diff.chats}
                )
            elif other_updates:
                self.dispatcher.queue_update(other_updates[0], {}, {})
        elif isinstance(updates, raw.types.UpdateShort):
            self.dispatcher.queue_update(updates.update, {}, {})

            if getattr(updates.update, "qts", None):
                await self._save_update_state(0, qts=updates.update.qts)
        elif isinstance(updates, raw.types.UpdatesTooLong):
            log.info(updates)
            self._fetch_missed_updates(0)

    @staticmethod
    def _get_update_channel_id(update) -> Optional[int]:
        if isinstance(update, raw.types.UpdateMessageWidgetData):
            # The only update with a pts whose channel is in a peer. Without it, the pts of the channel was saved as
            # that of the private chats, whose missed updates were then skipped
            return getattr(update.peer, "channel_id", None)

        return getattr(
            getattr(
                getattr(
                    update, "message", None
                ), "peer_id", None
            ), "channel_id", None
        ) or getattr(update, "channel_id", None)

    async def _save_update_states(self, updates):
        """Save the states of a batch of updates, once per chat, and fetch the updates it says were missed"""
        last_pts = {}
        last_qts = None

        for update in updates.updates:
            channel_id = self._get_update_channel_id(update)
            state_id = utils.get_channel_id(channel_id) if channel_id else 0
            pts = getattr(update, "pts", None)
            qts = getattr(update, "qts", None)

            if qts:
                last_qts = max(qts, last_qts or 0)

            if isinstance(update, raw.types.UpdateChannelTooLong):
                # Its pts is the channel's present state. Saved like any other, it replaced the last one received, and
                # the updates between the two were never fetched
                self._fetch_missed_updates(state_id, pts)
            elif pts:
                last_pts[state_id] = max(pts, last_pts.get(state_id, 0))

        if last_qts:
            await self._save_update_state(0, qts=last_qts)

        for state_id, pts in last_pts.items():
            await self._save_update_state(state_id, pts, date=updates.date)

    async def _save_update_state(self, id: int, pts: int = None, qts: int = None, date: int = None):
        """Remember the last update received, to know where to go on from after missing some.

        *id* is a channel's id, or 0 for private chats, basic groups and everything else. *pts* and *qts* count the
        updates, and never go back: updates that were missed arrive later than newer ones.
        """
        known_pts, known_qts, known_date = self.update_states.get(id, (None, None, None))

        state = (
            max((i for i in (pts, known_pts) if i is not None), default=None),
            max((i for i in (qts, known_qts) if i is not None), default=None),
            date or known_date
        )
        self.update_states[id] = state

        # A new qts alone is stored with the next pts, not to write to the database once more for such updates
        if pts is not None:
            await self.storage.update_state((id, *state, None))

    async def _forget_update_state(self, id: int):
        self.update_states.pop(id, None)
        await self.storage.update_state(id)

    def _fetch_missed_updates(self, id: int, pts: int = None):
        """Fetch, in the background, the updates Telegram didn't send because too many were missed.

        Only those missed since the client started: what came in before is skipped or recovered at the start, as
        chosen with *skip_updates*.
        """
        if self.no_updates or id in self.gap_recoveries:
            return

        # Taken now: the next update to arrive replaces it
        state = self.update_states.get(id, (None, None, None))

        if pts is not None and state[0] is not None and state[0] >= pts:
            return

        task = asyncio.get_running_loop().create_task(self._recover_missed_updates(id, pts, *state))
        self.gap_recoveries[id] = task
        task.add_done_callback(lambda _: self.gap_recoveries.pop(id, None))

    async def _recover_missed_updates(
        self, id: int, server_pts: Optional[int], pts: Optional[int], qts: Optional[int], date: Optional[int]
    ):
        if id == 0 and (pts is None or qts is None):
            try:
                state = await self.invoke(raw.functions.updates.GetState())
            except (RPCError, OSError) as e:
                log.warning("Unable to fetch the missed updates: %s", str(e) or repr(e))
                return

            server_pts = state.pts
            # From an unknown qts, updates that were handled long ago could be sent again
            qts = state.qts
            date = date or state.date

        if pts is None:
            if server_pts is not None:
                await self._save_update_state(id, server_pts, qts, date)
            return

        messages, others = await self._recover_gap(id, pts, qts, date)
        log.info("Fetched %s missed messages and %s missed updates", messages, others)

    async def recover_gaps(self) -> Tuple[int, int]:
        states = await self.storage.update_state()

        message_updates_counter = 0
        other_updates_counter = 0

        if not states:
            log.info("No states found, skipping recovery.")
            return (message_updates_counter, other_updates_counter)

        for id, pts, qts, date, _ in states:
            self.update_states.setdefault(id, (pts, qts, date))

        for id, pts, qts, date, _ in states:
            messages, others = await self._recover_gap(id, pts, qts, date)
            message_updates_counter += messages
            other_updates_counter += others

        log.info("Recovered %s messages and %s updates.", message_updates_counter, other_updates_counter)
        return (message_updates_counter, other_updates_counter)

    async def _recover_gap(self, id: int, pts: int, qts: Optional[int], date: Optional[int]) -> Tuple[int, int]:
        """Hand the updates missed since a state to the handlers; returns how many messages and other updates"""
        message_updates_counter = 0
        other_updates_counter = 0

        while True:
            asked = (pts, qts)

            try:
                diff = await self.invoke(
                    raw.functions.updates.GetChannelDifference(
                        channel=await self.resolve_peer(id),
                        filter=raw.types.ChannelMessagesFilterEmpty(),
                        pts=pts,
                        limit=10000,
                        force=False
                    ) if id < 0 else
                    raw.functions.updates.GetDifference(
                        pts=pts,
                        date=date or 0,
                        qts=qts or 0
                    )
                )
            except (ChannelPrivate, ChannelInvalid, PeerIdInvalid, PersistentTimestampInvalid):
                # The chat can't be read any more, or not from this state
                await self._forget_update_state(id)
                break
            except (RPCError, OSError) as e:
                # One chat must not keep the others from being recovered, or the client from starting. Its state is
                # kept: the next start tries again
                log.warning("Unable to recover the missed updates of %s: %s", id, str(e) or repr(e))
                break

            if isinstance(diff, raw.types.updates.ChannelDifferenceTooLong):
                log.warning("Too many updates of %s were missed to recover them", id)
                await self._save_update_state(id, diff.dialog.pts)
                break

            if isinstance(diff, raw.types.updates.ChannelDifferenceEmpty):
                await self._save_update_state(id, diff.pts)
                break

            if isinstance(diff, raw.types.updates.DifferenceEmpty):
                await self._save_update_state(id, pts, qts, diff.date)
                break

            if isinstance(diff, raw.types.updates.DifferenceTooLong):
                # Says from where on the updates can still be fetched
                pts = diff.pts

                if (pts, qts) == asked:
                    break

                continue

            if isinstance(diff, raw.types.updates.ChannelDifference):
                pts = diff.pts
                is_last = diff.final
            else:
                is_last = isinstance(diff, raw.types.updates.Difference)
                state = diff.state if is_last else diff.intermediate_state
                pts, qts, date = state.pts, state.qts, state.date

            users = {i.id: i for i in diff.users}
            chats = {i.id: i for i in diff.chats}

            for message in diff.new_messages:
                message_updates_counter += 1
                await self.dispatcher.queue_recovered_update(
                    raw.types.UpdateNewMessage(
                        message=message,
                        pts=pts,
                        pts_count=-1
                    ),
                    users,
                    chats
                )

            for update in diff.other_updates:
                other_updates_counter += 1
                await self.dispatcher.queue_recovered_update(update, users, chats)

            await self._save_update_state(id, pts, qts, date)

            if is_last or (pts, qts) == asked:
                break

        return (message_updates_counter, other_updates_counter)

    async def load_session(self):
        await self.storage.open()

        session_empty = any([
            await self.storage.test_mode() is None,
            await self.storage.auth_key() is None,
            await self.storage.user_id() is None,
            await self.storage.is_bot() is None
        ])

        if session_empty:
            if not self.api_id or not self.api_hash:
                raise AttributeError("The API key is required for new authorizations.")

            await self.storage.api_id(self.api_id)

            await self.storage.dc_id(2)
            await self.storage.date(0)

            await self.storage.test_mode(self.test_mode)
            await self.storage.auth_key(
                await Auth(
                    self, await self.storage.dc_id(),
                    await self.storage.test_mode()
                ).create()
            )
            await self.storage.user_id(None)
            await self.storage.is_bot(None)
        else:
            # Needed for migration from storage v2 to v3
            if not await self.storage.api_id():
                if self.api_id:
                    await self.storage.api_id(self.api_id)
                else:
                    while True:
                        try:
                            value = int(await ainput("Enter the api_id part of the API key: "))

                            if value <= 0:
                                print("Invalid value")
                                continue

                            confirm = (await ainput(f'Is "{value}" correct? (y/N): ')).lower()

                            if confirm == "y":
                                await self.storage.api_id(value)
                                break
                        except Exception as e:
                            print(e)

    def is_excluded(self, exclude, module):
        for e in exclude:
            if module == e or module.startswith(e + '.'):
                return True
        return False

    def load_plugins(self):
        if self.plugins:
            plugins = self.plugins.copy()

            for option in ["include", "exclude"]:
                if plugins.get(option, []):
                    plugins[option] = [
                        (i.split()[0], i.split()[1:] or None)
                        for i in self.plugins[option]
                    ]
        else:
            return

        if plugins.get("enabled", True):
            root = plugins["root"]
            include = plugins.get("include", [])
            exclude = plugins.get("exclude", [])

            exclude_plugins = []
            exclude_handlers = {}

            if exclude:
                for path, handler in exclude:
                    module_path = os.path.join(
                        root.replace(".", "/"), path.replace(".", "/")
                    )
                    if handler is None:
                        exclude_plugins.append(module_path.replace("/", ".").replace("\\", "."))
                    else:
                        exclude_handlers[module_path.replace("/", ".").replace("\\", ".")] = handler

            count = 0

            if not include:
                for current_root, _, filenames in os.walk(root.replace(".", "/")):
                    namespace = current_root.replace("/", ".").replace("\\", ".")
                    if "__pycache__" in namespace:
                        continue
                    if namespace in exclude_plugins:
                        log.warning(
                            '[%s] [LOAD] Ignoring namespace "%s"', self.name, namespace
                        )
                        continue
                    else:
                        for filename in filenames:
                            if filename.endswith(".py"):
                                module_path = namespace + "." + filename[:-3]
                                if module_path in exclude_plugins:
                                    log.warning(
                                        '[%s] [LOAD] Ignoring namespace "%s"',
                                        self.name,
                                        module_path,
                                    )
                                    continue
                                else:
                                    module = import_module(module_path)

                                    for name in vars(module).keys():

                                        # noinspection PyBroadException
                                        try:
                                            for handler, group in getattr(
                                                module, name
                                            ).handlers:
                                                if isinstance(
                                                    handler, Handler
                                                ) and isinstance(group, int):

                                                    if (
                                                        module_path in exclude_handlers
                                                        and name
                                                        in exclude_handlers[module_path]
                                                    ):
                                                        exclude_handlers[
                                                            module_path
                                                        ].remove(name)
                                                        log.warning(
                                                            '[{}] [LOAD] Ignoring function "{}" from group {} in "{}"'.format(
                                                                self.name,
                                                                name,
                                                                group,
                                                                module_path,
                                                            )
                                                        )
                                                        continue

                                                    self.add_handler(handler, group)

                                                    log.info(
                                                        '[{}] [LOAD] {}("{}") in group {} from "{}"'.format(
                                                            self.name,
                                                            type(handler).__name__,
                                                            name,
                                                            group,
                                                            module_path,
                                                        )
                                                    )

                                                    count += 1
                                        except Exception:
                                            pass
            else:
                for path, handlers in include:
                    module_path = root.replace("/", ".").replace("\\", ".") + "." + path
                    if self.is_excluded(exclude_plugins, module_path):
                        log.warning(
                            '[%s] [LOAD] Ignoring namespace "%s"', self.name, module_path
                        )
                        continue

                    warn_non_existent_functions = True

                    try:
                        module = import_module(module_path)
                    except ImportError:
                        log.warning(
                            '[%s] [LOAD] Ignoring non-existent module "%s"',
                            self.name,
                            module_path,
                        )
                        continue

                    if "__path__" in dir(module):
                        for current_root, _, filenames in os.walk(module_path.replace(".", "/")):
                            namespace = current_root.replace("/", ".").replace("\\", ".")
                            if "__pycache__" in namespace:
                                continue
                            if namespace in exclude_plugins:
                                log.warning(
                                    '[%s] [LOAD] Ignoring namespace "%s"', self.name, namespace
                                )
                                continue
                            else:
                                for filename in filenames:
                                    if filename.endswith(".py"):
                                        module_path = namespace + "." + filename[:-3]
                                        if module_path in exclude_plugins:
                                            log.warning(
                                                '[%s] [LOAD] Ignoring namespace "%s"',
                                                self.name,
                                                module_path,
                                            )
                                            continue
                                        else:
                                            module = import_module(module_path)

                                            for name in vars(module).keys():

                                                # noinspection PyBroadException
                                                try:
                                                    for handler, group in getattr(
                                                        module, name
                                                    ).handlers:
                                                        if isinstance(
                                                            handler, Handler
                                                        ) and isinstance(group, int):

                                                            if (
                                                                module_path in exclude_handlers
                                                                and name
                                                                in exclude_handlers[module_path]
                                                            ):
                                                                exclude_handlers[
                                                                    module_path
                                                                ].remove(name)
                                                                log.warning(
                                                                    '[{}] [LOAD] Ignoring function "{}" from group {} in "{}"'.format(
                                                                        self.name,
                                                                        name,
                                                                        group,
                                                                        module_path,
                                                                    )
                                                                )
                                                                continue

                                                            self.add_handler(handler, group)

                                                            log.info(
                                                                '[{}] [LOAD] {}("{}") in group {} from "{}"'.format(
                                                                    self.name,
                                                                    type(handler).__name__,
                                                                    name,
                                                                    group,
                                                                    module_path,
                                                                )
                                                            )

                                                            count += 1
                                                except Exception:
                                                    pass

                    if handlers is None:
                        handlers = vars(module).keys()
                        warn_non_existent_functions = False

                    for name in handlers:
                        # noinspection PyBroadException
                        try:
                            for handler, group in getattr(module, name).handlers:
                                if isinstance(handler, Handler) and isinstance(group, int):
                                    if (
                                        module_path in exclude_handlers
                                        and name in exclude_handlers[module_path]
                                    ):
                                        exclude_handlers[module_path].remove(name)
                                        log.warning(
                                            '[{}] [LOAD] Ignoring function "{}" from group {} in "{}"'.format(
                                                self.name, name, group, module_path
                                            )
                                        )
                                        continue
                                    self.add_handler(handler, group)

                                    log.info(
                                        '[{}] [LOAD] {}("{}") in group {} from "{}"'.format(
                                            self.name,
                                            type(handler).__name__,
                                            name,
                                            group,
                                            module_path,
                                        )
                                    )

                                    count += 1
                        except Exception:
                            if warn_non_existent_functions:
                                log.warning(
                                    '[{}] [LOAD] Ignoring non-existent function "{}" from "{}"'.format(
                                        self.name, name, module_path
                                    )
                                )

            for module in exclude_handlers:
                for handler in exclude_handlers[module]:
                    log.warning(
                        '[{}] [LOAD] Ignoring non-existent function "{}" from "{}"'.format(
                            self.name, handler, module
                        )
                    )

            if count > 0:
                log.info(
                    '[{}] Successfully loaded {} plugin{} from "{}"'.format(
                        self.name, count, "s" if count > 1 else "", root
                    )
                )
            else:
                log.warning('[%s] No plugin loaded from "%s"', self.name, root)

    async def handle_download(self, packet, replace: bool = True):
        """Download a file, to a file in *directory* or to memory. An existing file of the same name is replaced,
        unless *replace* is False: then the file gets a free name, e.g. "name (1).ext"."""
        file_id, directory, file_name, in_memory, file_size, progress, progress_args = packet

        if not in_memory:
            # Defense in depth against path traversal: the file must end up directly inside the target directory
            directory = os.path.abspath(directory)
            file_path = os.path.abspath(os.path.join(directory, file_name))

            if os.path.dirname(file_path) != directory:
                raise ValueError(f"Refusing to download outside of {directory}: {file_name!r}")

            os.makedirs(directory, exist_ok=True)

        # Each download writes to its own temporary file: two downloads with the same name used to share
        # "<name>.temp", truncating and moving each other's file
        temp_file_path = "" if in_memory else f"{file_path}.{os.urandom(4).hex()}.temp"
        file = BytesIO() if in_memory else open(temp_file_path, "xb")
        # Chunks are written in a thread, so a slow disk doesn't block the event loop
        part_file = PartFile(file)

        try:
            async with self.get_file_semaphore:
                # On disk, the chunks of a parallel download are written straight to their place in the file, and
                # none of them is yielded here
                chunks = self._iter_file(
                    file_id, file_size, 0, 0, progress, progress_args, part_file=None if in_memory else part_file
                )
                position = 0

                async with aclosing(chunks):
                    async for chunk in chunks:
                        await part_file.write(position, chunk)
                        position += len(chunk)
        except BaseException as e:
            if not in_memory:
                # A write cancelled with the download may still be running in its thread
                await part_file.wait()
                file.close()
                os.remove(temp_file_path)

            if isinstance(e, asyncio.CancelledError):
                raise e

            if isinstance(e, pyrogram.errors.FloodWait):
                raise e

            if not isinstance(e, pyrogram.StopTransmission):
                log.exception("Download failed")

            return None
        else:
            if in_memory:
                file.name = file_name
                return file
            else:
                file.close()

                if not replace:
                    file_path = utils.reserve_free_file_path(file_path)

                # Same directory, so the file is replaced at once (and an existing one overwritten, also on Windows)
                os.replace(temp_file_path, file_path)
                return file_path

    async def _get_media_session(self, dc_id: int, is_cdn: bool = False, connection: int = 0) -> Session:
        """Get the media session for a DC, creating it on first use.

        The session is kept and shared by every transfer to that DC until the client stops (terminate() closes it).
        Creating one per file meant a new connection each time and, for another DC, a new auth key exchange and an
        exported and imported authorization for every single download.

        A *connection* above 0 is one of the extra sessions of a big upload or a parallel download (see
        upload_connections and download_connections). To another DC, they use the auth key of the first one, which
        holds the imported authorization.
        """
        key = ("cdn", dc_id) if is_cdn else (dc_id, connection) if connection else dc_id
        session = self.media_sessions.get(key)

        if session is not None:
            return session

        # Got before taking the lock, which creating it takes too
        first = None

        if connection and not is_cdn and dc_id != await self.storage.dc_id():
            first = await self._get_media_session(dc_id)

        async with self.media_sessions_lock:
            # Another task may have created it while this one was waiting for the lock
            session = self.media_sessions.get(key)

            if session is not None:
                return session

            test_mode = await self.storage.test_mode()
            is_own_dc = not is_cdn and dc_id == await self.storage.dc_id()

            if first is not None:
                auth_key = first.auth_key
            elif is_own_dc:
                auth_key = await self.storage.auth_key()
            else:
                auth_key = await Auth(self, dc_id, test_mode).create()

            session = Session(self, dc_id, auth_key, test_mode, is_media=True, is_cdn=is_cdn)

            await session.start()

            try:
                # CDN DCs don't need an authorization, other DCs need the account's (once per auth key)
                if not is_own_dc and not is_cdn and first is None:
                    for _ in range(3):
                        exported_auth = await self.invoke(raw.functions.auth.ExportAuthorization(dc_id=dc_id))

                        try:
                            await session.invoke(
                                raw.functions.auth.ImportAuthorization(
                                    id=exported_auth.id,
                                    bytes=exported_auth.bytes
                                )
                            )
                        except AuthBytesInvalid:
                            continue
                        else:
                            break
                    else:
                        raise AuthBytesInvalid()
            except BaseException:
                await session.stop()
                raise

            # Only a session that is ready is kept: a failed one is created again next time
            self.media_sessions[key] = session

            return session

    def _upload_connections_count(self) -> int:
        """Connections of a big upload: upload_connections, or by default 8 for bots, 12 for users, 14 for premium."""
        if self.upload_connections:
            return self.upload_connections

        if getattr(self.me, "is_bot", False):
            return 8

        return 14 if getattr(self.me, "is_premium", False) else 12

    def _download_pool_size(self) -> Tuple[int, int]:
        """Connections and requests on each of a parallel download: 5 x 3, or 6 x 4 for premium users."""
        is_premium = bool(getattr(self.me, "is_premium", False))

        return self.download_connections or (6 if is_premium else 5), 4 if is_premium else 3

    def _get_transfer_limiter(self, direction: str) -> AdaptiveRateLimiter:
        """The rate limiter shared by all uploads ("upload") or downloads ("download") of the client."""
        rates = self.TRANSFER_RATES[direction]

        if getattr(self.me, "is_bot", False):
            rate = rates["bot"]
        elif getattr(self.me, "is_premium", False):
            rate = None
        else:
            rate = rates["user"]

        limiter = self.transfer_limiters.get(direction)

        if limiter is None:
            limiter = self.transfer_limiters[direction] = AdaptiveRateLimiter(rate)
        else:
            limiter.set_max_rate(rate)

        return limiter

    async def _call_progress(self, progress: Callable, *args):
        func = functools.partial(progress, *args)

        if inspect.iscoroutinefunction(progress):
            await func()
        else:
            await self.loop.run_in_executor(self.executor, func)

    @staticmethod
    def _file_location(file_id: FileId):
        file_type = file_id.file_type

        if file_type == FileType.CHAT_PHOTO:
            if file_id.chat_id > 0:
                peer = raw.types.InputPeerUser(
                    user_id=file_id.chat_id,
                    access_hash=file_id.chat_access_hash
                )
            else:
                if file_id.chat_access_hash == 0:
                    peer = raw.types.InputPeerChat(
                        chat_id=-file_id.chat_id
                    )
                else:
                    peer = raw.types.InputPeerChannel(
                        channel_id=utils.get_channel_id(file_id.chat_id),
                        access_hash=file_id.chat_access_hash
                    )

            return raw.types.InputPeerPhotoFileLocation(
                peer=peer,
                photo_id=file_id.media_id,
                big=file_id.thumbnail_source in (
                    ThumbnailSource.CHAT_PHOTO_BIG, ThumbnailSource.CHAT_PHOTO_BIG_LEGACY
                )
            )
        elif file_type == FileType.PHOTO:
            return raw.types.InputPhotoFileLocation(
                id=file_id.media_id,
                access_hash=file_id.access_hash,
                file_reference=file_id.file_reference,
                thumb_size=file_id.thumbnail_size
            )
        else:
            return raw.types.InputDocumentFileLocation(
                id=file_id.media_id,
                access_hash=file_id.access_hash,
                file_reference=file_id.file_reference,
                thumb_size=file_id.thumbnail_size
            )

    async def get_file(
        self,
        file_id: FileId,
        file_size: int = 0,
        limit: int = 0,
        offset: int = 0,
        progress: Callable = None,
        progress_args: tuple = ()
    ) -> Optional[AsyncGenerator[bytes, None]]:
        async with self.get_file_semaphore:
            chunks = self._iter_file(file_id, file_size, limit, offset, progress, progress_args)

            # Closed at once when the caller stops reading, which stops the requests of a parallel download
            async with aclosing(chunks):
                async for chunk in chunks:
                    yield chunk

    async def _iter_file(
        self,
        file_id: FileId,
        file_size: int,
        limit: int,
        offset: int,
        progress: Callable,
        progress_args: tuple,
        part_file: Optional[PartFile] = None
    ) -> AsyncGenerator[bytes, None]:
        """Yield the chunks of a file in order (see get_file).

        A file whose size is known and that has more than one chunk to download is fetched over several connections
        (see download_connections). With a *part_file* its chunks are then written straight to their place in it, and
        none of them is yielded.
        """
        location = self._file_location(file_id)
        current = 0
        total = abs(limit) or (1 << 31) - 1
        chunk_size = 1024 * 1024
        offset_bytes = abs(offset) * chunk_size
        throttle = utils.ProgressThrottle(self.progress_interval)
        # Unknown, like 0: media built by hand have file_size=None, which the comparisons below can't take
        # ("0 < None" raised TypeError for every download of such media, with or without a progress callback)
        file_size = file_size or 0

        async def report_progress(is_last: bool):
            # The last chunk is always reported when progress callbacks are throttled
            if progress and throttle(is_last):
                await self._call_progress(
                    progress, min(offset_bytes, file_size) if file_size != 0 else offset_bytes, file_size,
                    *progress_args
                )

        dc_id = file_id.dc_id

        # One media session per DC is kept for all transfers (see _get_media_session)
        session = await self._get_media_session(dc_id)
        # Paced by the client's download rate; flood waits of a chunk are waited out (see pyrogram.transfers)
        send_chunk = PartSender(self._get_transfer_limiter("download"), "download")

        # Errors are raised, not logged and swallowed: ending the generator early would make a failed download,
        # or a CDN chunk that failed its hash check, look like a complete (truncated) file to the caller
        r = await send_chunk(
            session,
            raw.functions.upload.GetFile(
                location=location,
                offset=offset_bytes,
                limit=chunk_size
            )
        )

        if isinstance(r, raw.types.upload.File):
            start = offset_bytes // chunk_size
            end = min(math.ceil(file_size / chunk_size), start + total)

            if end - start > 1:
                # The first chunk came over the first connection, the others come over several at once
                if len(r.bytes) != chunk_size:
                    raise ValueError(
                        f"Telegram sent {len(r.bytes)} bytes at offset {offset_bytes} instead of {chunk_size}: the "
                        f"download is incomplete"
                    )

                connections, workers = self._download_pool_size()
                download_args = dict(
                    open_connection=lambda connection: self._get_media_session(dc_id, connection=connection),
                    connections=connections,
                    workers=workers,
                    location=location,
                    file_size=file_size,
                    start=start + 1,
                    end=end,
                    chunk_size=chunk_size,
                    sender=send_chunk
                )

                if part_file is not None:
                    first_byte = offset_bytes
                    size = min(end * chunk_size, file_size) - first_byte
                    written = 0
                    progress_lock = asyncio.Lock()

                    async def write(index: int, data: bytes):
                        nonlocal written, offset_bytes

                        await part_file.write(index * chunk_size - first_byte, data)

                        # Chunks arrive out of order: the bytes written so far are reported, one callback at a time
                        async with progress_lock:
                            written += len(data)
                            offset_bytes = first_byte + written
                            await report_progress(written >= size)

                    # Holes are never saved: every chunk must be written, or the download fails (see ParallelDownload)
                    await part_file.truncate(size)
                    await write(start, r.bytes)
                    await ParallelDownload(**download_args, deliver=write).run()
                    return

                download = ParallelDownload(**download_args, budget=self.read_ahead_budget)
                # The next chunks are fetched while the reader has the first one
                download.begin()

                try:
                    yield r.bytes
                    current += 1
                    offset_bytes += chunk_size
                    await report_progress(False)

                    async with aclosing(download.ordered()) as chunks:
                        async for chunk in chunks:
                            yield chunk
                            current += 1
                            offset_bytes += chunk_size
                            await report_progress(current >= total or file_size <= offset_bytes)
                finally:
                    await download.close()

                return

            while True:
                chunk = r.bytes

                yield chunk

                current += 1
                offset_bytes += chunk_size

                await report_progress(len(chunk) < chunk_size or current >= total or 0 < file_size <= offset_bytes)

                if len(chunk) < chunk_size or current >= total:
                    break

                r = await send_chunk(
                    session,
                    raw.functions.upload.GetFile(
                        location=location,
                        offset=offset_bytes,
                        limit=chunk_size
                    )
                )

        elif isinstance(r, raw.types.upload.FileCdnRedirect):
            cdn_session = await self._get_media_session(r.dc_id, is_cdn=True)
            # Hashes of the file's parts by offset, starting with those that come with the redirect
            cdn_hashes = {h.offset: h for h in r.file_hashes}

            while True:
                r2 = await cdn_session.invoke(
                    raw.functions.upload.GetCdnFile(
                        file_token=r.file_token,
                        offset=offset_bytes,
                        limit=chunk_size
                    )
                )

                if isinstance(r2, raw.types.upload.CdnFileReuploadNeeded):
                    # An error is raised, e.g. VolumeLocNotFound when the file can't be put back on the CDN: it
                    # used to end the download quietly, so what had been fetched looked like the whole file
                    await session.invoke(
                        raw.functions.upload.ReuploadCdnFile(
                            file_token=r.file_token,
                            request_token=r2.request_token
                        )
                    )

                    continue

                chunk = r2.bytes

                # https://core.telegram.org/cdn#decrypting-files
                decrypted_chunk = aes.ctr256_decrypt(
                    chunk,
                    r.encryption_key,
                    bytearray(
                        r.encryption_iv[:-4]
                        + (offset_bytes // 16).to_bytes(4, "big")
                    )
                )

                # https://core.telegram.org/cdn#verifying-files
                # Every byte must be covered by a hash from the main DC, found by its offset: only the hashes
                # that came back used to be checked, so parts without one (or all of the chunk, with no hashes
                # at all) were accepted from the CDN unverified.
                position = offset_bytes

                while position < offset_bytes + len(decrypted_chunk):
                    h = cdn_hashes.pop(position, None)

                    if h is None:
                        hashes = await session.invoke(
                            raw.functions.upload.GetCdnFileHashes(
                                file_token=r.file_token,
                                offset=position
                            )
                        )

                        cdn_hashes.update((i.offset, i) for i in hashes if i.offset >= position)
                        h = cdn_hashes.pop(position, None)

                    CDNFileHashMismatch.check(
                        h is not None and h.limit > 0,
                        "a hash is given for every part of the file"
                    )

                    cdn_chunk = decrypted_chunk[position - offset_bytes:position - offset_bytes + h.limit]
                    CDNFileHashMismatch.check(
                        h.hash == sha256(cdn_chunk).digest(),
                        "h.hash == sha256(cdn_chunk).digest()"
                    )

                    position += h.limit

                # A short chunk ends the file. The CDN could end it early at a part boundary, where every part
                # it sent still matches its hash: the file must be as long as Telegram says (when the size is
                # known), and no hash may be left for a part after the end.
                if len(chunk) < chunk_size:
                    end = offset_bytes + len(chunk)

                    CDNFileHashMismatch.check(
                        end >= (file_size or 0) and not any(offset >= end for offset in cdn_hashes),
                        "the CDN sent the whole file"
                    )

                yield decrypted_chunk

                current += 1
                offset_bytes += chunk_size

                await report_progress(len(chunk) < chunk_size or current >= total or 0 < file_size <= offset_bytes)

                if len(chunk) < chunk_size or current >= total:
                    break

    def guess_mime_type(self, filename: str) -> Optional[str]:
        return self.mimetypes.guess_type(filename)[0]

    def guess_extension(self, mime_type: str) -> Optional[str]:
        return self.mimetypes.guess_extension(mime_type)


class Cache:
    def __init__(self, capacity: int):
        self.capacity = capacity
        self.store = {}

    def __getitem__(self, key):
        return self.store.get(key, None)

    def __setitem__(self, key, value):
        if key in self.store:
            del self.store[key]

        self.store[key] = value

        if len(self.store) > self.capacity:
            for _ in range(self.capacity // 2 + 1):
                del self.store[next(iter(self.store))]
