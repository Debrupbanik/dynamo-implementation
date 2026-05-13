"""
SQLite Storage Engine — Paper §5

Production Dynamo uses BDB or MySQL. This implementation uses SQLite
to provide persistent storage that can survive process restarts.
"""

from __future__ import annotations

import sqlite3
import json
import os
import asyncio
from typing import Any
from .base import StorageEngine
from .versioned_object_store import VersionedObject
from dynamo.versioning import VectorClock


class SQLiteStorageEngine(StorageEngine):
    """
    Persistent storage engine using SQLite.
    Each node has its own .db file.
    """

    def __init__(self, node_id: str, db_path: str = "data"):
        self.node_id = node_id
        if not os.path.exists(db_path):
            os.makedirs(db_path)
        
        self.db_file = os.path.join(db_path, f"{node_id}.db")
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_file) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS objects (
                    key TEXT,
                    value BLOB,
                    clock TEXT,
                    timestamp REAL,
                    PRIMARY KEY (key, clock)
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_key ON objects(key)")

    async def get(self, key: str) -> list[VersionedObject]:
        def _get():
            with sqlite3.connect(self.db_file) as conn:
                cursor = conn.execute(
                    "SELECT key, value, clock, timestamp FROM objects WHERE key = ?", 
                    (key,)
                )
                rows = cursor.fetchall()
                return [
                    VersionedObject(
                        key=r[0],
                        value=r[1],
                        clock=VectorClock.from_dict(json.loads(r[2])),
                        timestamp=r[3]
                    ) for r in rows
                ]
        
        return await asyncio.to_thread(_get)

    async def put(self, key: str, obj: VersionedObject) -> None:
        def _put():
            # Syntactic reconciliation before write
            existing_versions = self._get_sync(key)
            
            # Check if this version is dominated or dominates others
            new_versions = []
            is_dominated = False
            
            for existing in existing_versions:
                if obj.clock.descends(existing.clock):
                    # obj is newer, will replace existing in the DB logic
                    continue
                elif existing.clock.descends(obj.clock):
                    is_dominated = True
                    new_versions.append(existing)
                else:
                    new_versions.append(existing)

            if is_dominated:
                return

            with sqlite3.connect(self.db_file) as conn:
                # 1. Delete dominated versions
                for existing in existing_versions:
                    if obj.clock.descends(existing.clock):
                        conn.execute(
                            "DELETE FROM objects WHERE key = ? AND clock = ?",
                            (key, json.dumps(existing.clock.to_dict()))
                        )
                
                # 2. Insert new version
                conn.execute(
                    "INSERT OR REPLACE INTO objects (key, value, clock, timestamp) VALUES (?, ?, ?, ?)",
                    (key, obj.value, json.dumps(obj.clock.to_dict()), obj.timestamp)
                )

        await asyncio.to_thread(_put)

    def _get_sync(self, key: str) -> list[VersionedObject]:
        with sqlite3.connect(self.db_file) as conn:
            cursor = conn.execute("SELECT key, value, clock, timestamp FROM objects WHERE key = ?", (key,))
            rows = cursor.fetchall()
            return [
                VersionedObject(
                    key=r[0],
                    value=r[1],
                    clock=VectorClock.from_dict(json.loads(r[2])),
                    timestamp=r[3]
                ) for r in rows
            ]

    async def delete(self, key: str) -> None:
        def _delete():
            with sqlite3.connect(self.db_file) as conn:
                conn.execute("DELETE FROM objects WHERE key = ?", (key,))
        await asyncio.to_thread(_delete)

    async def keys(self) -> list[str]:
        def _keys():
            with sqlite3.connect(self.db_file) as conn:
                cursor = conn.execute("SELECT DISTINCT key FROM objects")
                return [r[0] for r in cursor.fetchall()]
        return await asyncio.to_thread(_keys)

    async def all_items(self) -> dict[str, list[VersionedObject]]:
        def _all():
            with sqlite3.connect(self.db_file) as conn:
                cursor = conn.execute("SELECT key, value, clock, timestamp FROM objects")
                rows = cursor.fetchall()
                result = {}
                for r in rows:
                    key = r[0]
                    obj = VersionedObject(
                        key=key,
                        value=r[1],
                        clock=VectorClock.from_dict(json.loads(r[2])),
                        timestamp=r[3]
                    )
                    if key not in result: result[key] = []
                    result[key].append(obj)
                return result
        return await asyncio.to_thread(_all)

    async def key_count(self) -> int:
        def _count():
            with sqlite3.connect(self.db_file) as conn:
                return conn.execute("SELECT COUNT(DISTINCT key) FROM objects").fetchone()[0]
        return await asyncio.to_thread(_count)

    async def size_bytes(self) -> int:
        return os.path.getsize(self.db_file) if os.path.exists(self.db_file) else 0

    def get_stats(self) -> dict:
        # Synchronous helper for stats
        with sqlite3.connect(self.db_file) as conn:
            total_keys = conn.execute("SELECT COUNT(DISTINCT key) FROM objects").fetchone()[0]
            total_versions = conn.execute("SELECT COUNT(*) FROM objects").fetchone()[0]
            
            # Count keys with conflicts (more than 1 version)
            cursor = conn.execute("SELECT key, COUNT(*) FROM objects GROUP BY key HAVING COUNT(*) > 1")
            conflicted_keys = len(cursor.fetchall())

            return {
                "total_keys": total_keys,
                "total_versions": total_versions,
                "conflicted_keys": conflicted_keys,
                "engine": "sqlite"
            }
