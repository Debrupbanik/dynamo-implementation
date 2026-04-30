"""
In-Memory Storage Engine

Simple dict-based storage for development and testing.
Production Dynamo uses BDB or MySQL, but memory store
is perfect for demonstrating the distributed algorithms.
"""

from __future__ import annotations

import sys
import copy
from .base import StorageEngine
from .versioned_object_store import VersionedObject


class MemoryStorageEngine(StorageEngine):
    """
    In-memory storage engine using a Python dictionary.
    Stores multiple versions per key to support vector clock versioning.
    """

    def __init__(self):
        self._store: dict[str, list[VersionedObject]] = {}

    async def get(self, key: str) -> list[VersionedObject]:
        """Return all versions of the object, or empty list if not found."""
        if key not in self._store:
            return []
        return copy.deepcopy(self._store[key])

    async def put(self, key: str, obj: VersionedObject) -> None:
        """
        Store a new version of an object.

        Performs syntactic reconciliation:
        - If new version descends from existing versions, replace them
        - If new version conflicts with existing, keep both
        - If new version is an ancestor of existing, discard it
        """
        if key not in self._store:
            self._store[key] = [copy.deepcopy(obj)]
            return

        new_versions = []
        is_dominated = False

        for existing in self._store[key]:
            if obj.clock.descends(existing.clock):
                # New version supersedes existing — drop existing
                continue
            elif existing.clock.descends(obj.clock):
                # Existing supersedes new — new is stale
                is_dominated = True
                new_versions.append(existing)
            else:
                # Concurrent / conflicting — keep both
                new_versions.append(existing)

        if not is_dominated:
            new_versions.append(copy.deepcopy(obj))

        self._store[key] = new_versions

    async def delete(self, key: str) -> None:
        self._store.pop(key, None)

    async def keys(self) -> list[str]:
        return list(self._store.keys())

    async def all_items(self) -> dict[str, list[VersionedObject]]:
        return copy.deepcopy(self._store)

    async def key_count(self) -> int:
        return len(self._store)

    async def size_bytes(self) -> int:
        """Approximate memory usage."""
        total = 0
        for key, versions in self._store.items():
            total += sys.getsizeof(key)
            for v in versions:
                total += sys.getsizeof(v.value) + sys.getsizeof(v.key)
        return total

    def get_stats(self) -> dict:
        """Return storage statistics for the frontend dashboard."""
        total_versions = sum(len(v) for v in self._store.values())
        conflicted_keys = sum(1 for v in self._store.values() if len(v) > 1)

        return {
            "total_keys": len(self._store),
            "total_versions": total_versions,
            "conflicted_keys": conflicted_keys,
            "keys_with_versions": {
                key: len(versions) for key, versions in self._store.items()
            },
        }
