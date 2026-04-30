"""
Versioned Object — Paper §4.1, §4.4

Dynamo treats both the key and the object supplied by the caller
as an opaque array of bytes. Each modification creates a new,
immutable version of the data with an associated vector clock.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from .vector_clock import VectorClock


@dataclass
class VersionedObject:
    """
    An object stored in Dynamo with its version metadata.

    Paper §4.1: "Dynamo stores objects associated with a key through
    a simple interface... The context encodes system metadata about
    the object that is opaque to the caller and includes information
    such as the version of the object."
    """

    key: str
    value: bytes  # Opaque blob — paper: "binary objects, usually < 1MB"
    clock: VectorClock = field(default_factory=VectorClock)
    timestamp: float = field(default_factory=time.time)  # Physical timestamp

    def to_dict(self) -> dict:
        """Serialize for network transmission."""
        return {
            "key": self.key,
            "value": self.value.decode("utf-8", errors="replace"),
            "clock": self.clock.to_dict(),
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: dict) -> VersionedObject:
        """Deserialize from network."""
        return cls(
            key=data["key"],
            value=data["value"].encode("utf-8") if isinstance(data["value"], str) else data["value"],
            clock=VectorClock.from_dict(data["clock"]),
            timestamp=data["timestamp"],
        )


@dataclass
class Context:
    """
    Opaque context returned to clients on get(), passed back on put().
    Contains the vector clock(s) from the read, enabling the system
    to verify causal consistency on subsequent writes.
    """

    vector_clocks: list[VectorClock] = field(default_factory=list)

    def get_merged_clock(self) -> VectorClock:
        """
        Merge all clocks in the context into one.
        Paper §4.4: On reconciliation, the context is a summary
        of all divergent version clocks.
        """
        if not self.vector_clocks:
            return VectorClock()

        merged = self.vector_clocks[0]
        for clock in self.vector_clocks[1:]:
            merged = merged.merge(clock)
        return merged

    def to_dict(self) -> dict:
        return {
            "vector_clocks": [vc.to_dict() for vc in self.vector_clocks]
        }

    @classmethod
    def from_dict(cls, data: dict) -> Context:
        return cls(
            vector_clocks=[
                VectorClock.from_dict(vc) for vc in data.get("vector_clocks", [])
            ]
        )
