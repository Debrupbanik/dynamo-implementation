"""
Consistent Hash Ring — Paper §4.2

Dynamo's partitioning scheme relies on consistent hashing to distribute
the load across multiple storage hosts. The output range of the hash
function is treated as a fixed circular space (ring). Each node is
assigned multiple "virtual nodes" (tokens) on the ring.

Key insight: Virtual nodes solve two problems:
  1. Non-uniform data distribution from random placement
  2. Heterogeneity — powerful nodes get more virtual nodes
"""

import hashlib
import bisect
from typing import Optional


class HashRing:
    """
    Consistent hash ring with virtual nodes.

    Each physical node maps to `num_virtual_nodes` positions on a
    2^128 ring (MD5 hash space). Keys are assigned to the first
    node encountered walking clockwise from their hash position.
    """

    def __init__(self, num_virtual_nodes: int = 150):
        self.num_virtual_nodes = num_virtual_nodes
        self._ring_keys: list[int] = []  # Sorted list of hash positions
        self._ring_map: dict[int, str] = {}  # hash_position → node_id
        self._nodes: dict[str, list[int]] = {}  # node_id → [token positions]

    @property
    def nodes(self) -> list[str]:
        """Return list of all physical node IDs."""
        return list(self._nodes.keys())

    @property
    def node_count(self) -> int:
        return len(self._nodes)

    def _hash(self, value: str) -> int:
        """
        MD5 hash → 128-bit integer position on ring.
        Paper §4.1: "applies a MD5 hash on the key to generate
        a 128-bit identifier"
        """
        return int(hashlib.md5(value.encode()).hexdigest(), 16)

    def add_node(self, node_id: str) -> list[int]:
        """
        Add a physical node to the ring with `num_virtual_nodes` tokens.

        Paper §4.2: "each node gets assigned to multiple points in the ring.
        Dynamo uses the concept of 'virtual nodes'."

        Returns the list of token positions assigned to this node.
        """
        if node_id in self._nodes:
            return self._nodes[node_id]

        tokens = []
        for i in range(self.num_virtual_nodes):
            # Generate deterministic but well-distributed token positions
            token_key = f"{node_id}:vnode:{i}"
            position = self._hash(token_key)
            tokens.append(position)
            self._ring_map[position] = node_id
            bisect.insort(self._ring_keys, position)

        self._nodes[node_id] = sorted(tokens)
        return tokens

    def remove_node(self, node_id: str) -> None:
        """
        Remove all virtual nodes for this physical node.

        Paper §4.2: "departure or arrival of a node only affects
        its immediate neighbors and other nodes remain unaffected"
        """
        if node_id not in self._nodes:
            return

        for position in self._nodes[node_id]:
            del self._ring_map[position]
            idx = bisect.bisect_left(self._ring_keys, position)
            if idx < len(self._ring_keys) and self._ring_keys[idx] == position:
                self._ring_keys.pop(idx)

        del self._nodes[node_id]

    def get_node(self, key: str) -> Optional[str]:
        """
        Find the primary node responsible for this key.

        Paper §4.2: "Each data item identified by a key is assigned to a
        node by hashing the data item's key to yield its position on the
        ring, and then walking the ring clockwise to find the first node
        with a position larger than the item's position."
        """
        if not self._ring_keys:
            return None

        key_hash = self._hash(key)
        # Find first position >= key_hash (walk clockwise)
        idx = bisect.bisect_right(self._ring_keys, key_hash)

        # Wrap around the ring
        if idx >= len(self._ring_keys):
            idx = 0

        return self._ring_map[self._ring_keys[idx]]

    def get_preference_list(self, key: str, n: int) -> list[str]:
        """
        Return N distinct physical nodes walking clockwise from key's position.

        Paper §4.3: "The list of nodes that is responsible for storing a
        particular key is called the preference list."

        Paper §4.3: "the preference list for a key is constructed by skipping
        positions in the ring to ensure that the list contains only distinct
        physical nodes."
        """
        if not self._ring_keys:
            return []

        n = min(n, len(self._nodes))
        key_hash = self._hash(key)
        idx = bisect.bisect_right(self._ring_keys, key_hash)

        preference_list = []
        seen_nodes: set[str] = set()
        checked = 0

        while len(preference_list) < n and checked < len(self._ring_keys):
            pos = self._ring_keys[(idx + checked) % len(self._ring_keys)]
            node_id = self._ring_map[pos]

            # Skip duplicate physical nodes (critical for virtual nodes!)
            if node_id not in seen_nodes:
                preference_list.append(node_id)
                seen_nodes.add(node_id)

            checked += 1

        return preference_list

    def get_node_key_ranges(self, node_id: str) -> list[tuple[int, int]]:
        """
        Return the key ranges this node is responsible for.
        Each range is (start, end] on the ring.
        """
        if node_id not in self._nodes:
            return []

        ranges = []
        for position in self._nodes[node_id]:
            # Find predecessor position on ring
            idx = bisect.bisect_left(self._ring_keys, position)
            pred_idx = (idx - 1) % len(self._ring_keys)
            pred_pos = self._ring_keys[pred_idx]
            ranges.append((pred_pos, position))

        return ranges

    def get_ring_state(self) -> dict:
        """Return serializable ring state for the frontend visualization."""
        nodes_info = {}
        for node_id, tokens in self._nodes.items():
            nodes_info[node_id] = {
                "tokens": tokens,
                "token_count": len(tokens),
            }

        return {
            "nodes": nodes_info,
            "total_tokens": len(self._ring_keys),
            "ring_size": 2**128,
        }

    def get_key_placement(self, key: str, n: int) -> dict:
        """Get detailed key placement info for visualization."""
        key_hash = self._hash(key)
        preference_list = self.get_preference_list(key, n)

        return {
            "key": key,
            "hash": key_hash,
            "hash_hex": hashlib.md5(key.encode()).hexdigest(),
            "primary_node": preference_list[0] if preference_list else None,
            "preference_list": preference_list,
            "replica_count": len(preference_list),
        }
