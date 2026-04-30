"""
Gossip Protocol — Paper §4.8

A gossip-based protocol propagates membership changes and maintains
an eventually consistent view of membership. Each node contacts a
peer chosen at random every second and the two nodes efficiently
reconcile their persisted membership change histories.
"""

from __future__ import annotations

import time
import random
import asyncio
from dataclasses import dataclass, field
from typing import Optional, Callable, Awaitable


@dataclass
class MemberInfo:
    """Information about a cluster member."""
    node_id: str
    host: str
    port: int
    tokens: list[int] = field(default_factory=list)
    status: str = "alive"  # alive, suspected, dead
    last_heartbeat: float = field(default_factory=time.time)


@dataclass
class MembershipChange:
    """
    Paper §4.8.1: "The node that serves the request writes the membership
    change and its time of issue to persistent store. The membership changes
    form a history."
    """
    change_type: str  # "join" or "leave"
    node_id: str
    host: str = ""
    port: int = 0
    tokens: list[int] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


class GossipProtocol:
    """
    Decentralized membership management via gossip.

    Paper §4.8.1: "Each node contacts a peer chosen at random every second
    and the two nodes efficiently reconcile their persisted membership
    change histories."
    """

    def __init__(
        self,
        node_id: str,
        host: str,
        port: int,
        seed_nodes: list[tuple[str, str, int]] | None = None,
    ):
        self.node_id = node_id
        self.host = host
        self.port = port
        self.members: dict[str, MemberInfo] = {}
        self.membership_history: list[MembershipChange] = []
        self.seed_nodes = seed_nodes or []
        self._gossip_callbacks: list[Callable[[dict], Awaitable[None]]] = []
        self._running = False

        # Register self
        self.members[node_id] = MemberInfo(
            node_id=node_id, host=host, port=port, status="alive"
        )

    def register_callback(self, callback: Callable[[dict], Awaitable[None]]):
        """Register callback for membership changes (to update hash ring, etc.)."""
        self._gossip_callbacks.append(callback)

    def handle_join(self, node_id: str, host: str, port: int, tokens: list[int]) -> None:
        """
        Process a node join event.

        Paper §4.8.1: "An administrator uses a command line tool or a browser
        to connect to a Dynamo node and issue a membership change."
        """
        change = MembershipChange(
            change_type="join",
            node_id=node_id,
            host=host,
            port=port,
            tokens=tokens,
        )
        self.membership_history.append(change)

        self.members[node_id] = MemberInfo(
            node_id=node_id,
            host=host,
            port=port,
            tokens=tokens,
            status="alive",
        )

    def handle_leave(self, node_id: str) -> None:
        """Process a node leave event."""
        change = MembershipChange(
            change_type="leave",
            node_id=node_id,
            timestamp=time.time(),
        )
        self.membership_history.append(change)

        if node_id in self.members:
            self.members[node_id].status = "dead"

    def reconcile(self, remote_history: list[dict], remote_members: dict) -> list[dict]:
        """
        Reconcile membership histories between two nodes.

        Paper §4.8.1: "Each node contacts a peer chosen at random every second
        and the two nodes efficiently reconcile their persisted membership
        change histories."

        Returns the local history for the remote node to reconcile.
        """
        # Merge remote membership history
        local_timestamps = {
            (c.node_id, c.change_type): c.timestamp
            for c in self.membership_history
        }

        for remote_change_data in remote_history:
            key = (remote_change_data["node_id"], remote_change_data["change_type"])
            remote_ts = remote_change_data["timestamp"]

            if key not in local_timestamps or remote_ts > local_timestamps[key]:
                change = MembershipChange(
                    change_type=remote_change_data["change_type"],
                    node_id=remote_change_data["node_id"],
                    host=remote_change_data.get("host", ""),
                    port=remote_change_data.get("port", 0),
                    tokens=remote_change_data.get("tokens", []),
                    timestamp=remote_ts,
                )
                self.membership_history.append(change)

                if change.change_type == "join":
                    self.members[change.node_id] = MemberInfo(
                        node_id=change.node_id,
                        host=change.host,
                        port=change.port,
                        tokens=change.tokens,
                        status="alive",
                    )
                elif change.change_type == "leave" and change.node_id in self.members:
                    self.members[change.node_id].status = "dead"

        # Update from remote member states
        for node_id, member_data in remote_members.items():
            if node_id not in self.members:
                self.members[node_id] = MemberInfo(
                    node_id=node_id,
                    host=member_data.get("host", ""),
                    port=member_data.get("port", 0),
                    tokens=member_data.get("tokens", []),
                    status=member_data.get("status", "alive"),
                    last_heartbeat=member_data.get("last_heartbeat", time.time()),
                )

        # Return our history for the remote to reconcile
        return self.get_history_dict()

    def get_alive_members(self) -> list[MemberInfo]:
        """Return all members currently considered alive."""
        return [m for m in self.members.values() if m.status == "alive"]

    def get_random_peer(self) -> Optional[MemberInfo]:
        """Pick a random alive peer for gossip (excluding self)."""
        peers = [
            m for m in self.members.values()
            if m.node_id != self.node_id and m.status == "alive"
        ]
        return random.choice(peers) if peers else None

    def get_history_dict(self) -> list[dict]:
        """Serialize membership history for gossip exchange."""
        return [
            {
                "change_type": c.change_type,
                "node_id": c.node_id,
                "host": c.host,
                "port": c.port,
                "tokens": c.tokens,
                "timestamp": c.timestamp,
            }
            for c in self.membership_history
        ]

    def get_members_dict(self) -> dict:
        """Serialize member state for gossip exchange."""
        return {
            node_id: {
                "node_id": m.node_id,
                "host": m.host,
                "port": m.port,
                "tokens": m.tokens,
                "status": m.status,
                "last_heartbeat": m.last_heartbeat,
            }
            for node_id, m in self.members.items()
        }

    def get_state(self) -> dict:
        """Return full gossip state for frontend visualization."""
        return {
            "node_id": self.node_id,
            "members": self.get_members_dict(),
            "history_length": len(self.membership_history),
            "alive_count": len(self.get_alive_members()),
        }
