"""
Failure Detector — Paper §4.8.3

Failure detection in Dynamo is used to avoid attempts to communicate
with unreachable peers during get() and put() operations.

Paper §4.8.3: "a purely local notion of failure detection is entirely
sufficient: node A may consider node B failed if node B does not respond
to node A's messages (even if B is responsive to node C's messages)."
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class NodeHealth:
    """Health state for a single node as seen by this detector."""
    node_id: str
    is_alive: bool = True
    last_response_time: float = field(default_factory=time.time)
    consecutive_failures: int = 0
    suspected_at: float | None = None


class FailureDetector:
    """
    Purely local failure detection.

    Each node maintains its own view of which peers are alive.
    No global consensus needed — this is per-node perspective.

    Paper §4.8.3: "Node A quickly discovers that a node B is
    unresponsive when B fails to respond to a message; Node A
    then uses alternate nodes to service requests that map to
    B's partitions; A periodically retries B to check for the
    latter's recovery."
    """

    def __init__(self, timeout_ms: int = 2000, failure_threshold: int = 3):
        self._nodes: dict[str, NodeHealth] = {}
        self.timeout_ms = timeout_ms
        self.failure_threshold = failure_threshold

    def register_node(self, node_id: str) -> None:
        """Register a node to track."""
        if node_id not in self._nodes:
            self._nodes[node_id] = NodeHealth(node_id=node_id)

    def mark_alive(self, node_id: str) -> None:
        """Mark node as alive (received a successful response)."""
        if node_id not in self._nodes:
            self._nodes[node_id] = NodeHealth(node_id=node_id)

        node = self._nodes[node_id]
        node.is_alive = True
        node.last_response_time = time.time()
        node.consecutive_failures = 0
        node.suspected_at = None

    def mark_failed(self, node_id: str) -> None:
        """Record a failed communication attempt."""
        if node_id not in self._nodes:
            self._nodes[node_id] = NodeHealth(node_id=node_id)

        node = self._nodes[node_id]
        node.consecutive_failures += 1

        if node.consecutive_failures >= self.failure_threshold:
            node.is_alive = False
            if node.suspected_at is None:
                node.suspected_at = time.time()

    def is_alive(self, node_id: str) -> bool:
        """Check if a node is considered alive from this node's perspective."""
        if node_id not in self._nodes:
            return True  # Unknown nodes assumed alive until proven otherwise

        node = self._nodes[node_id]

        # Also check timeout
        elapsed_ms = (time.time() - node.last_response_time) * 1000
        if elapsed_ms > self.timeout_ms and node.consecutive_failures > 0:
            node.is_alive = False
            return False

        return node.is_alive

    def get_alive_nodes(self) -> list[str]:
        """Return all nodes considered alive."""
        return [nid for nid in self._nodes if self.is_alive(nid)]

    def get_suspected_nodes(self) -> list[str]:
        """Return nodes suspected to be down."""
        return [nid for nid, h in self._nodes.items() if not h.is_alive]

    def get_state(self) -> dict:
        """Return detector state for frontend visualization."""
        return {
            node_id: {
                "is_alive": health.is_alive,
                "last_response": health.last_response_time,
                "consecutive_failures": health.consecutive_failures,
                "suspected_at": health.suspected_at,
                "time_since_response_ms": (time.time() - health.last_response_time) * 1000,
            }
            for node_id, health in self._nodes.items()
        }
