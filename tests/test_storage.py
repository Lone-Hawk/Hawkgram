#  Hawkgram - Telegram MTProto API Client Library for Python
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

"""SQLite session storage: what is written and when it is committed"""

import asyncio
import sqlite3

import pytest

from pyrogram.storage import FileStorage
from pyrogram.storage.sqlite_storage import UNAME_SCHEMA


async def open_storage(tmp_path, commit_delay=0.2):
    storage = FileStorage("account", tmp_path)
    storage.COMMIT_DELAY = commit_delay
    await storage.open()

    return storage


def committed(tmp_path, query):
    """What another connection sees: only data that has been committed to the file"""
    reader = sqlite3.connect(str(tmp_path / "account.session"))

    try:
        return reader.execute(query).fetchall()
    finally:
        reader.close()


async def write_updates(storage, count):
    for pts in range(1, count + 1):
        await storage.update_peers([(pts, pts * 10, "user", f"user{pts}", None)])
        await storage.update_usernames([(pts, f"alias{pts}")])
        await storage.update_state((0, pts, None, 1, None))


@pytest.mark.asyncio
async def test_updates_are_committed_together(tmp_path):
    storage = await open_storage(tmp_path)

    # The usernames table is ensured (and committed) once, on first use
    await storage.update_usernames([])
    await storage.save()

    statements = []
    storage.conn.set_trace_callback(statements.append)

    await write_updates(storage, 100)

    # Each update used to be committed (and synced to disk) on its own, several times
    assert statements.count("COMMIT") == 0
    assert committed(tmp_path, "SELECT pts FROM update_state") == []

    await asyncio.sleep(0.4)

    assert statements.count("COMMIT") == 1
    assert committed(tmp_path, "SELECT pts FROM update_state") == [(100,)]
    assert len(committed(tmp_path, "SELECT id FROM peers")) == 100
    assert len(committed(tmp_path, "SELECT id FROM usernames")) == 100

    await storage.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("finish", ["save", "close"])
async def test_pending_changes_are_committed_on_save_and_close(tmp_path, finish):
    storage = await open_storage(tmp_path, commit_delay=60)

    await write_updates(storage, 3)
    await getattr(storage, finish)()

    assert committed(tmp_path, "SELECT pts FROM update_state") == [(3,)]
    assert len(committed(tmp_path, "SELECT id FROM peers")) == 3

    if finish == "save":
        # The delayed commit was cancelled with the save
        assert storage._commit_handle is None
        await storage.close()


@pytest.mark.asyncio
async def test_removed_states_are_committed(tmp_path):
    storage = await open_storage(tmp_path)

    await storage.update_state((-1001, 5, None, 1, None))
    await storage.update_state((-1002, 6, None, 1, None))
    await storage.save()

    await storage.update_state(-1001)
    await storage.remove_state(-1002)
    await asyncio.sleep(0.4)

    assert committed(tmp_path, "SELECT id FROM update_state") == []

    await storage.close()


@pytest.mark.asyncio
async def test_usernames_replace_the_previous_ones_of_a_peer(tmp_path):
    storage = await open_storage(tmp_path)

    await storage.update_usernames([(1, "first"), (1, "second"), (2, "other")])
    await storage.update_usernames([(1, "third")])

    assert storage.conn.execute("SELECT id, peer_id FROM usernames ORDER BY id").fetchall() == [
        ("other", 2), ("third", 1)
    ]

    await storage.close()


@pytest.mark.asyncio
async def test_usernames_table_is_created_for_older_session_files(tmp_path):
    storage = await open_storage(tmp_path)
    storage.conn.execute("DROP TABLE usernames")
    storage.conn.commit()
    await storage.close()

    storage = await open_storage(tmp_path)
    await storage.update_usernames([(1, "alias")])
    await storage.update_usernames([(1, "alias2")])

    assert storage.conn.execute("SELECT id FROM usernames").fetchall() == [("alias2",)]
    assert "usernames" in UNAME_SCHEMA

    await storage.close()


def test_commit_scheduled_on_a_closed_loop_does_not_block_later_commits(tmp_path):
    async def write(storage):
        await storage.update_state((0, 1, None, 1, None))

    storage = FileStorage("account", tmp_path)
    storage.COMMIT_DELAY = 0.1

    loop = asyncio.new_event_loop()
    loop.run_until_complete(storage.open())
    loop.run_until_complete(write(storage))
    loop.close()

    async def later():
        await storage.update_state((0, 2, None, 1, None))
        await asyncio.sleep(0.3)

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(later())
        assert committed(tmp_path, "SELECT pts FROM update_state") == [(2,)]
        loop.run_until_complete(storage.close())
    finally:
        loop.close()


# ---------------------------------------------------------------------------------------------------------------
# MongoDB storage
# ---------------------------------------------------------------------------------------------------------------

class FakeCollection:
    """The async collection methods MongoStorage.delete() may use (like Motor/async_pymongo, no remove())"""

    def __init__(self, documents, fail=False):
        self.documents = documents
        self.fail = fail

    async def delete_one(self, query):
        if self.fail:
            raise ConnectionError("database unreachable")
        self.documents[:] = [d for d in self.documents if d["_id"] != query["_id"]]

    async def delete_many(self, query):
        assert query == {}
        self.documents.clear()


def mongo_storage(remove_peers, fail=False):
    pytest.importorskip("pymongo")
    from pyrogram.storage.mongo_storage import MongoStorage

    storage = MongoStorage.__new__(MongoStorage)
    storage._session = FakeCollection([{"_id": 0, "auth_key": b"key"}], fail=fail)
    storage._states = FakeCollection([{"_id": 0, "pts": 1}])
    storage._peer = FakeCollection([{"_id": 1}])
    storage._usernames = FakeCollection([{"_id": "alias", "peer_id": 1}])
    storage._remove_peers = remove_peers

    return storage


@pytest.mark.asyncio
async def test_mongo_delete_removes_the_peers_when_asked():
    # remove() doesn't exist in current drivers: the AttributeError was swallowed and the peers were kept
    storage = mongo_storage(remove_peers=True)

    await storage.delete()

    assert storage._session.documents == [] and storage._states.documents == []
    assert storage._peer.documents == [] and storage._usernames.documents == []


@pytest.mark.asyncio
async def test_mongo_delete_keeps_the_peers_by_default():
    storage = mongo_storage(remove_peers=False)

    await storage.delete()

    assert storage._session.documents == [] and storage._states.documents == []
    assert storage._peer.documents == [{"_id": 1}]


@pytest.mark.asyncio
async def test_mongo_delete_failures_are_raised():
    storage = mongo_storage(remove_peers=True, fail=True)

    # log_out() used to report success while the session stayed in the database
    with pytest.raises(ConnectionError):
        await storage.delete()

    assert storage._session.documents != []


class MemoryCollection:
    """An in-memory stand-in for an async MongoDB collection (Motor/async_pymongo), enough for MongoStorage"""

    def __init__(self):
        self.documents = {}

    @staticmethod
    def _matches(document, query):
        return all(document.get(key) == value for key, value in query.items())

    def _first(self, query):
        return next((d for d in self.documents.values() if self._matches(d, query)), None)

    async def find_one(self, query, projection=None):
        document = self._first(query)
        return dict(document) if document is not None else None

    async def insert_one(self, document):
        assert document["_id"] not in self.documents
        self.documents[document["_id"]] = dict(document)

    async def update_one(self, query, update, upsert=False):
        document = self._first(query)

        if document is None:
            if not upsert:
                return
            document = self.documents[query["_id"]] = dict(query)

        document.update(update["$set"])

    async def delete_one(self, query):
        document = self._first(query)
        if document is not None:
            del self.documents[document["_id"]]

    async def delete_many(self, query):
        for key in [k for k, d in self.documents.items() if self._matches(d, query)]:
            del self.documents[key]

    async def bulk_write(self, operations):
        from pymongo import DeleteMany, UpdateOne

        for operation in operations:
            if isinstance(operation, UpdateOne):
                await self.update_one(operation._filter, operation._doc, operation._upsert)
            elif isinstance(operation, DeleteMany):
                await self.delete_many(operation._filter)
            else:
                raise AssertionError(f"unexpected bulk operation {operation!r}")

    async def find(self):
        for document in list(self.documents.values()):
            yield dict(document)


def memory_mongo_storage():
    pytest.importorskip("pymongo")
    from pyrogram.storage.mongo_storage import MongoStorage

    storage = MongoStorage.__new__(MongoStorage)
    storage.name = "account"
    storage.lock = asyncio.Lock()
    storage._session = MemoryCollection()
    storage._peer = MemoryCollection()
    storage._usernames = MemoryCollection()
    storage._states = MemoryCollection()
    storage._remove_peers = False

    return storage


@pytest.mark.asyncio
async def test_mongo_session_fields_round_trip():
    # Each accessor finds its field name from the call stack (inspect.stack): a refactor that changes the call
    # depth would read and write the wrong fields
    storage = memory_mongo_storage()
    await storage.open()
    await storage.open()  # a second open keeps the existing session

    assert len(storage._session.documents) == 1
    assert await storage.dc_id() == 2 and await storage.auth_key() == b""

    values = {"dc_id": 4, "api_id": 12345, "test_mode": False, "auth_key": b"k" * 256, "date": 1700000000,
              "user_id": 777, "is_bot": True}

    for name, value in values.items():
        await getattr(storage, name)(value)

    for name, value in values.items():
        assert await getattr(storage, name)() == value, name

    assert storage._session.documents[0] == {"_id": 0, **values}


@pytest.mark.asyncio
async def test_mongo_session_string_export():
    storage = memory_mongo_storage()
    await storage.open()

    for name, value in {"dc_id": 2, "api_id": 1, "test_mode": False, "auth_key": b"a" * 256, "user_id": 5,
                        "is_bot": False}.items():
        await getattr(storage, name)(value)

    from pyrogram.storage import MemoryStorage

    copy = MemoryStorage("copy", session_string=await storage.export_session_string())
    await copy.open()

    assert await copy.auth_key() == b"a" * 256 and await copy.user_id() == 5 and await copy.dc_id() == 2


@pytest.mark.asyncio
async def test_mongo_peers_by_id_username_and_phone():
    from pyrogram import raw

    storage = memory_mongo_storage()
    await storage.update_peers([
        (11, 110, "user", "alice", "15550001"),
        (-1000000000022, 220, "channel", "news", None),
    ])
    await storage.update_peers([])  # nothing to write: no bulk_write call with an empty list

    assert await storage.get_peer_by_id(11) == raw.types.InputPeerUser(user_id=11, access_hash=110)
    assert await storage.get_peer_by_id(-1000000000022) == raw.types.InputPeerChannel(channel_id=22, access_hash=220)
    assert await storage.get_peer_by_username("alice") == raw.types.InputPeerUser(user_id=11, access_hash=110)
    assert await storage.get_peer_by_phone_number("15550001") == raw.types.InputPeerUser(user_id=11, access_hash=110)

    # A peer seen again keeps one document, with its new access hash
    await storage.update_peers([(11, 111, "user", "alice", "15550001")])
    assert len(storage._peer.documents) == 2
    assert (await storage.get_peer_by_id(11)).access_hash == 111

    for lookup, key in ((storage.get_peer_by_id, 99), (storage.get_peer_by_username, "nobody"),
                        (storage.get_peer_by_phone_number, "000")):
        with pytest.raises(KeyError):
            await lookup(key)


@pytest.mark.asyncio
async def test_mongo_secondary_usernames_and_expiry(monkeypatch):
    from pyrogram import raw
    from pyrogram.storage import mongo_storage as module

    storage = memory_mongo_storage()
    now = [1_000_000]
    monkeypatch.setattr(module.time, "time", lambda: now[0])

    await storage.update_peers([(11, 110, "user", "alice", None)])
    await storage.update_usernames([(11, "alice_alt"), (11, "alice_two")])

    assert await storage.get_peer_by_username("alice_alt") == raw.types.InputPeerUser(user_id=11, access_hash=110)

    # New usernames of a peer replace its old ones
    await storage.update_usernames([(11, "alice_new")])
    assert set(storage._usernames.documents) == {"alice_new"}
    with pytest.raises(KeyError):
        await storage.get_peer_by_username("alice_alt")

    # Usernames older than USERNAME_TTL aren't trusted any more
    now[0] += storage.USERNAME_TTL + 1
    for username in ("alice", "alice_new"):
        with pytest.raises(KeyError):
            await storage.get_peer_by_username(username)


@pytest.mark.asyncio
async def test_mongo_update_states():
    storage = memory_mongo_storage()

    assert await storage.update_state() is None

    await storage.update_state((0, 10, 1, 100, 5))
    await storage.update_state((-1000000000022, 7, None, 101, None))
    await storage.update_state((0, 11, 1, 102, 6))  # replaces the state of the same chat

    assert sorted(await storage.update_state()) == [[-1000000000022, 7, None, 101, None], [0, 11, 1, 102, 6]]

    await storage.update_state(-1000000000022)  # an int removes that chat's state
    await storage.remove_state(0)
    assert await storage.update_state() is None


# ---------------------------------------------------------------------------------------------------------------
# Session strings (MemoryStorage)
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_session_string_round_trip():
    from pyrogram.storage import MemoryStorage

    source = MemoryStorage("source")
    await source.open()
    for name, value in {"dc_id": 5, "api_id": 98765, "test_mode": True, "auth_key": bytes(range(256)),
                        "user_id": 2 ** 40, "is_bot": False}.items():
        await getattr(source, name)(value)

    copy = MemoryStorage("copy", session_string=await source.export_session_string())
    await copy.open()

    # SQLite keeps booleans as 0/1
    assert await copy.dc_id() == 5 and await copy.api_id() == 98765 and bool(await copy.test_mode()) is True
    assert await copy.auth_key() == bytes(range(256))
    assert await copy.user_id() == 2 ** 40 and bool(await copy.is_bot()) is False
    assert await copy.date() == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("fmt, user_id", [(">B?256sI?", 123456), (">B?256sQ?", 2 ** 40)])
async def test_old_session_string_formats_still_open(fmt, user_id, caplog):
    import base64
    import struct

    from pyrogram.storage import MemoryStorage

    packed = struct.pack(fmt, 4, False, b"o" * 256, user_id, True)
    session_string = base64.urlsafe_b64encode(packed).decode().rstrip("=")

    storage = MemoryStorage("old", session_string=session_string)
    await storage.open()

    assert await storage.dc_id() == 4 and await storage.auth_key() == b"o" * 256
    assert await storage.user_id() == user_id and bool(await storage.is_bot()) is True
    assert await storage.api_id() is None
    assert "old session string format" in caplog.text
