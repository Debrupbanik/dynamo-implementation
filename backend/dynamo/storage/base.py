"""
Storage Engine — Paper §5

Dynamo's local persistence component allows for different storage engines
to be plugged in. The main reason for designing a pluggable persistence
component is to choose the storage engine best suited for an application's
access patterns.

Engines used in production: BDB Transactional Data Store, BDB Java Edition,
MySQL, and an in-memory buffer with persistent backing store.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from .versioned_object_store import VersionedObject


class StorageEngine(ABC):
    """Abstract interface for pluggable storage backends."""

    @abstractmethod
    async def get(self, key: str) -> list[VersionedObject]:
        """Retrieve all versions of an object by key."""
        ...

    @abstractmethod
    async def put(self, key: str, obj: VersionedObject) -> None:
        """Store a versioned object. May store multiple versions per key."""
        ...

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete all versions of an object."""
        ...

    @abstractmethod
    async def keys(self) -> list[str]:
        """Return all keys stored in this engine."""
        ...

    @abstractmethod
    async def all_items(self) -> dict[str, list[VersionedObject]]:
        """Return all stored data (for Merkle tree building, etc.)."""
        ...

    @abstractmethod
    async def key_count(self) -> int:
        """Return total number of unique keys."""
        ...

    @abstractmethod
    async def size_bytes(self) -> int:
        """Approximate storage size in bytes."""
        ...
