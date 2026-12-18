#  Hawkgram - Telegram MTProto API Client Library for Python
#  Copyright (C) 2022 Animesh Murmu <https://github.com/animeshxd>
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
import time
from collections import OrderedDict
from typing import List, Tuple, Any

from .dummy_client import DummyMongoClient
from pymongo import MongoClient, UpdateOne, DeleteMany
from pyrogram.storage.storage import Storage
from pyrogram.storage.sqlite_storage import get_input_peer


class MongoStorage(Storage):
    """
    Initializes a new session.

    Parameters:
        - name (`str`):
            The session name used for database name.

        - connection (`obj`):
            Mongodb connections object.
            ~async_pymongo.AsyncClient or ~motor.motor_asyncio.AsyncIOMotorClient object

        - remove_peers (`bool`, *optional*):
            Flag to remove data in the peers collection. If set to True, 
            the data related to peers will be removed everytime client log out. 
            If set to False or None, the data will not be removed.

    Example:
        import async_pymongo

        conn = async_pymongo.AsyncClient("mongodb://...")
        bot_db = conn["my_bot"]
        session = MongoStorage("my_session", connection=conn, remove_peers=True)
    """
    lock: asyncio.Lock
    USERNAME_TTL = 8 * 60 * 60
    # Peers kept in memory, those used last
    PEER_CACHE_SIZE = 10_000
    # An unchanged peer is written again after this many seconds. Has to stay well below USERNAME_TTL, which counts
    # from the last write: a peer that keeps being seen must not expire.
    PEER_REWRITE_INTERVAL = 60 * 60

    def __init__(
        self,
        name: str,
        connection: DummyMongoClient,
        remove_peers: bool = False
    ):
        super().__init__(name=name)
        database = None

        if isinstance(connection, DummyMongoClient):
            if isinstance(connection, MongoClient):
                raise Exception("Pymongo MongoClient object is not supported! please use async mongodb driver such as async_pymongo and motor.")
            database = connection[name]
        else:
            raise Exception("Wrong connection object type! please pass valid connection object to connection parameter!")

        self.lock = asyncio.Lock()
        self.database = database
        self._peer = database['peers']
        self._session = database['session']
        self._usernames = database['usernames']
        self._states = database['update_state']
        self._remove_peers = remove_peers

        # What the database holds, so that it isn't asked or told again: every answer and update from Telegram brings
        # its users and chats, nearly always unchanged. Only this client may write to the database while it runs.
        self._fields = {}
        # id -> ((id, access_hash, type, username, phone_number), time written), or ((id, access_hash, type), None)
        # for a peer that was only read
        self._peer_cache = OrderedDict()
        # id -> [writes under way, the peer they write or None if they differ]
        self._peer_writes = {}

    def _clear_cache(self):
        self._fields = {}
        self._peer_cache.clear()

    def _cache_peer(self, peer: tuple, written_at: int = None):
        self._peer_cache[peer[0]] = (peer, written_at)
        self._peer_cache.move_to_end(peer[0])

        while len(self._peer_cache) > self.PEER_CACHE_SIZE:
            self._peer_cache.popitem(last=False)

    def _is_peer_written(self, peer: tuple, now: int) -> bool:
        cached, written_at = self._peer_cache.get(peer[0], (None, None))

        # A clock that went back gives a negative age: written again as well
        return cached == peer and written_at is not None and 0 <= now - written_at < self.PEER_REWRITE_INTERVAL

    async def open(self):
        """

        dc_id     INTEGER PRIMARY KEY,
        api_id    INTEGER,
        test_mode INTEGER,
        auth_key  BLOB,
        date      INTEGER NOT NULL,
        user_id   INTEGER,
        is_bot    INTEGER
        """
        # The session may have been changed by another process while this client was stopped
        self._clear_cache()

        session = await self._session.find_one({'_id': 0})

        if not session:
            session = {
                '_id': 0,
                'dc_id': 2,
                'api_id': None,
                'test_mode': None,
                'auth_key': b'',
                'date': 0,
                'user_id': 0,
                'is_bot': 0,

            }
            await self._session.insert_one(session)

        self._fields = dict(session)

    async def save(self):
        pass

    async def close(self):
        pass

    async def delete(self):
        # Errors are raised: a failure used to be ignored, leaving the logged out session (or the peers) in the
        # database while log_out() reported success. Collection.remove() doesn't exist in pymongo 4 or the async
        # drivers, so remove_peers never removed anything.
        try:
            await self._session.delete_one({'_id': 0})
            # The update states belong to the deleted session, like in a deleted session file
            await self._states.delete_many({})

            if self._remove_peers:
                await self._peer.delete_many({})
                await self._usernames.delete_many({})
        finally:
            # Also after a failure, which may have come after the session was deleted
            self._clear_cache()

    async def update_peers(self, peers: List[Tuple[int, int, str, str, str]]):
        """(id, access_hash, type, username, phone_number)"""
        s = int(time.time())
        peers = [peer for peer in map(tuple, peers) if not self._is_peer_written(peer, s)]
        bulk = [
            UpdateOne(
                {'_id': i[0]},
                {'$set': {
                    'access_hash': i[1], 
                    'type': i[2], 
                    'username': i[3], 
                    'phone_number': i[4],
                    'last_update_on': s
                }},
                upsert=True
            ) for i in peers
        ]
        if not bulk:
            return

        for peer in peers:
            # What the database holds is unknown until the write is done
            self._peer_cache.pop(peer[0], None)
            writes = self._peer_writes.setdefault(peer[0], [0, peer])
            writes[0] += 1

            # Different writes of a peer at the same time may reach the database in any order: none is remembered
            if writes[1] != peer:
                writes[1] = None

        written = False

        try:
            await self._peer.bulk_write(
                bulk
            )
            written = True
        finally:
            for peer in peers:
                writes = self._peer_writes[peer[0]]
                writes[0] -= 1

                if not writes[0]:
                    del self._peer_writes[peer[0]]

                if written and writes[1] == peer:
                    self._cache_peer(peer, s)

    async def update_usernames(self, usernames: List[Tuple[int, str]]):
        s = int(time.time())
        bulk_delete = [
            DeleteMany(
                {'peer_id': i[0]}
            ) for i in usernames
        ]
        bulk = [
            UpdateOne(
                {'_id': i[1]},
                {'$set': {
                    'peer_id': i[0],
                    'last_update_on': s
                }},
                upsert=True
            ) for i in usernames
        ]
        if not bulk:
            return
        await self._usernames.bulk_write(
            bulk_delete
        )
        await self._usernames.bulk_write(
            bulk
        )

    async def update_state(self, value: Tuple[int, int, int, int, int] = object):
        if value is object:
            states = [[state['_id'],state['pts'],state['qts'],state['date'],state['seq']] async for state in self._states.find()]
            return states if len(states) > 0 else None
        else:
            if isinstance(value, int):
                await self._states.delete_one({'_id': value})
            else:
                await self._states.update_one({'_id': value[0]}, {'$set': {'pts': value[1], 'qts': value[2], 'date': value[3], 'seq': value[4]}}, upsert=True)

    async def remove_state(self, chat_id):
        await self._states.delete_one({'_id': chat_id})

    async def get_peer_by_id(self, peer_id: int):
        if peer_id in self._peer_cache:
            self._peer_cache.move_to_end(peer_id)
            return get_input_peer(*self._peer_cache[peer_id][0][:3])

        # id, access_hash, type
        r = await self._peer.find_one({'_id': peer_id}, {'_id': 1, 'access_hash': 1, 'type': 1})
        if not r:
            raise KeyError(f"ID not found: {peer_id}")

        # A write that started or finished during the read is newer than what was read
        if peer_id not in self._peer_cache and peer_id not in self._peer_writes:
            self._cache_peer((r['_id'], r['access_hash'], r['type']))

        return get_input_peer(r['_id'], r['access_hash'], r['type'])

    async def get_peer_by_username(self, username: str):
        # id, access_hash, type, last_update_on,
        r = await self._peer.find_one({'username': username},
                                      {'_id': 1, 'access_hash': 1, 'type': 1, 'last_update_on': 1})

        if r is None:
            r2 = await self._usernames.find_one({'_id': username},
                                          {'peer_id': 1, 'last_update_on': 1})
            if r2 is None:
                raise KeyError(f"Username not found: {username}")
            if abs(time.time() - r2['last_update_on']) > self.USERNAME_TTL:
                raise KeyError(f"Username expired: {username}")
            r = await self._peer.find_one({'_id': r2['peer_id']},
                                          {'_id': 1, 'access_hash': 1, 'type': 1, 'last_update_on': 1})
            if r is None:
                raise KeyError(f"Username not found: {username}")

        if abs(time.time() - r['last_update_on']) > self.USERNAME_TTL:
            raise KeyError(f"Username expired: {username}")

        return get_input_peer(r['_id'], r['access_hash'], r['type'])

    async def get_peer_by_phone_number(self, phone_number: str):

        #  _id, access_hash, type,
        r = await self._peer.find_one({'phone_number': phone_number},
                                      {'_id': 1, 'access_hash': 1, 'type': 1})

        if r is None:
            raise KeyError(f"Phone number not found: {phone_number}")

        return get_input_peer(r['_id'], r['access_hash'], r['type'])

    async def _accessor(self, field: str, value: Any = object):
        if value is not object:
            await self._session.update_one({'_id': 0}, {'$set': {field: value}}, upsert=True)
            self._fields[field] = value
            return

        if field not in self._fields:
            session = await self._session.find_one({'_id': 0})

            if not session:
                return

            # Fields written in the meantime are newer than what was read
            self._fields = {**session, **self._fields}

        return self._fields[field]

    async def dc_id(self, value: int = object):
        return await self._accessor('dc_id', value)

    async def api_id(self, value: int = object):
        return await self._accessor('api_id', value)

    async def test_mode(self, value: bool = object):
        return await self._accessor('test_mode', value)

    async def auth_key(self, value: bytes = object):
        return await self._accessor('auth_key', value)

    async def date(self, value: int = object):
        return await self._accessor('date', value)

    async def user_id(self, value: int = object):
        return await self._accessor('user_id', value)

    async def is_bot(self, value: bool = object):
        return await self._accessor('is_bot', value)
