"""
Vector Clocks — Paper §4.4

Dynamo uses vector clocks to capture causality between different versions
of the same object. A vector clock is a list of (node, counter) pairs.

Key operations:
  - descends(other): True if self causally follows other
  - conflicts_with(other): True if neither descends from the other (concurrent)
  - merge(other): Combine clocks during reconciliation
  - truncate(): Remove oldest entry when size > threshold (Paper: ~10)
"""

from __future__ import annotations

import time
import copy
from dataclasses import dataclass, field


@dataclass
class VectorClock:
    """
    A vector clock is effectively a list of (node, counter) pairs.
    One vector clock is associated with every version of every object.

    Paper §4.4: "One can determine whether two versions of an object are
    on parallel branches or have a causal ordering, by examining their
    vector clocks."
    """

    # node_id → (counter, last_updated_timestamp)
    clock: dict[str, tuple[int, float]] = field(default_factory=dict)

    TRUNCATION_THRESHOLD: int = 10  # Paper: "say 10"

    def increment(self, node_id: str) -> VectorClock:
        """
        Increment counter for node_id (called when this node coordinates a write).

        Paper §4.4 example: When Sx handles a write, it increases its
        sequence number: [(Sx, 1)] → [(Sx, 2)]
        """
        new_clock = VectorClock(clock=copy.deepcopy(self.clock))
        current = new_clock.clock.get(node_id, (0, 0.0))
        new_clock.clock[node_id] = (current[0] + 1, time.time())
        return new_clock

    def merge(self, other: VectorClock) -> VectorClock:
        """
        Merge two clocks by taking max counter for each node.
        Used during reconciliation of divergent versions.

        Paper §4.4 example: Merging D3 [(Sx,2),(Sy,1)] with D4 [(Sx,2),(Sz,1)]
        yields context [(Sx,2),(Sy,1),(Sz,1)]
        """
        merged = VectorClock(clock=copy.deepcopy(self.clock))

        for node_id, (counter, ts) in other.clock.items():
            if node_id in merged.clock:
                existing_counter, existing_ts = merged.clock[node_id]
                merged.clock[node_id] = (
                    max(existing_counter, counter),
                    max(existing_ts, ts),
                )
            else:
                merged.clock[node_id] = (counter, ts)

        return merged

    def descends(self, other: VectorClock) -> bool:
        """
        Returns True if self causally descends from other.

        Paper §4.4: "If the counters on the first object's clock are
        less-than-or-equal to all of the nodes in the second clock,
        then the first is an ancestor of the second and can be forgotten."

        self descends from other iff:
        - For every (node, counter) in other, self has that node with counter >= other's counter
        """
        for node_id, (counter, _) in other.clock.items():
            self_counter = self.clock.get(node_id, (0, 0.0))[0]
            if self_counter < counter:
                return False
        return True

    def conflicts_with(self, other: VectorClock) -> bool:
        """
        Returns True if neither clock descends from the other (concurrent/conflicting).

        Paper §4.4: "Otherwise, the two changes are considered to be
        in conflict and require reconciliation."
        """
        return not self.descends(other) and not other.descends(self)

    def truncate(self) -> VectorClock:
        """
        Remove the oldest entry when clock size exceeds threshold.

        Paper §4.4: "When the number of (node, counter) pairs in the
        vector clock reaches a threshold (say 10), the oldest pair is
        removed from the clock."
        """
        if len(self.clock) <= self.TRUNCATION_THRESHOLD:
            return VectorClock(clock=copy.deepcopy(self.clock))

        new_clock = VectorClock(clock=copy.deepcopy(self.clock))

        # Sort by timestamp, remove oldest entries
        sorted_entries = sorted(
            new_clock.clock.items(), key=lambda x: x[1][1]  # Sort by timestamp
        )

        while len(new_clock.clock) > self.TRUNCATION_THRESHOLD:
            oldest_node = sorted_entries.pop(0)[0]
            del new_clock.clock[oldest_node]

        return new_clock

    def to_dict(self) -> dict:
        """Serialize for network transmission and frontend display."""
        return {
            node_id: {"counter": counter, "timestamp": ts}
            for node_id, (counter, ts) in self.clock.items()
        }

    @classmethod
    def from_dict(cls, data: dict) -> VectorClock:
        """Deserialize from network/storage."""
        clock = {}
        for node_id, info in data.items():
            clock[node_id] = (info["counter"], info["timestamp"])
        return cls(clock=clock)

    def __repr__(self) -> str:
        pairs = ", ".join(
            f"({node}, {counter})"
            for node, (counter, _) in sorted(self.clock.items())
        )
        return f"VectorClock([{pairs}])"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, VectorClock):
            return NotImplemented
        # Compare only counters, not timestamps
        self_counters = {n: c for n, (c, _) in self.clock.items()}
        other_counters = {n: c for n, (c, _) in other.clock.items()}
        return self_counters == other_counters
