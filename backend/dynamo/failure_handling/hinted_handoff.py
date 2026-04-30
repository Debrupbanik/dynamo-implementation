"""
Hinted Handoff — Paper §4.6

When a node is temporarily down, writes intended for it are sent
to the next healthy node with a "hint" indicating the intended
recipient. When the original node recovers, the hinted replicas
are delivered back and then deleted from the temporary holder.
"""

from __future__ import annotations

import time
import asyncio
from dataclasses import dataclass, field
from dynamo.versioning import VersionedObject


@dataclass
class HintedReplica:
    """A replica stored on behalf of a temporarily failed node."""
    intended_node: str  # The node this data was supposed to go to
    key: str
    obj: VersionedObject
    stored_at: float = field(default_factory=time.time)


class HintedHandoffStore:
    """
    Paper §4.6: "Nodes that receive hinted replicas will keep them in a
    separate local database that is scanned periodically. Upon detecting
    that A has recovered, D will attempt to deliver the replica to A.
    Once the transfer succeeds, D may delete the object from its local
    store without decreasing the total number of replicas in the system."
    """

    def __init__(self):
        # intended_node_id → list of hinted replicas
        self._hints: dict[str, list[HintedReplica]] = {}
        self._delivery_log: list[dict] = []  # For frontend visualization

    async def store_hint(
        self, intended_node: str, key: str, obj: VersionedObject
    ) -> None:
        """Store a hinted replica meant for a temporarily failed node."""
        hint = HintedReplica(intended_node=intended_node, key=key, obj=obj)

        if intended_node not in self._hints:
            self._hints[intended_node] = []
        self._hints[intended_node].append(hint)

    async def get_hints_for_node(self, node_id: str) -> list[HintedReplica]:
        """Get all hinted replicas meant for a specific node."""
        return self._hints.get(node_id, [])

    async def remove_hints_for_node(self, node_id: str) -> None:
        """Remove all delivered hints for a node."""
        count = len(self._hints.pop(node_id, []))
        if count > 0:
            self._delivery_log.append({
                "node_id": node_id,
                "hints_delivered": count,
                "timestamp": time.time(),
            })

    async def remove_hint(self, intended_node: str, key: str) -> None:
        """Remove a specific hint after successful delivery."""
        if intended_node in self._hints:
            self._hints[intended_node] = [
                h for h in self._hints[intended_node] if h.key != key
            ]
            if not self._hints[intended_node]:
                del self._hints[intended_node]

    def get_pending_count(self) -> int:
        """Total number of pending hinted replicas."""
        return sum(len(hints) for hints in self._hints.values())

    def get_state(self) -> dict:
        """Return hinted handoff state for frontend visualization."""
        return {
            "pending_hints": {
                node_id: [
                    {
                        "key": h.key,
                        "intended_node": h.intended_node,
                        "stored_at": h.stored_at,
                        "age_seconds": time.time() - h.stored_at,
                    }
                    for h in hints
                ]
                for node_id, hints in self._hints.items()
            },
            "total_pending": self.get_pending_count(),
            "delivery_log": self._delivery_log[-20:],  # Last 20 deliveries
        }
