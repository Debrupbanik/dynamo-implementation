"""
Merkle Tree — Paper §4.7

Dynamo uses Merkle trees for anti-entropy to detect inconsistencies
between replicas faster and to minimize the amount of transferred data.

Paper §4.7: "A Merkle tree is a hash tree where leaves are hashes of
the values of individual keys. Parent nodes higher in the tree are
hashes of their respective children."
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class MerkleNode:
    """A node in the Merkle hash tree."""
    hash_value: str
    left: Optional['MerkleNode'] = None
    right: Optional['MerkleNode'] = None
    key: Optional[str] = None  # Only set for leaf nodes
    is_leaf: bool = False


class MerkleTree:
    """
    Hash tree for efficient replica comparison.

    Paper §4.7: "The principal advantage of Merkle tree is that each branch
    of the tree can be checked independently without requiring nodes to
    download the entire tree or the entire data set."

    Usage:
    1. Each node builds a Merkle tree for each key range it hosts
    2. Two nodes exchange root hashes for shared key ranges
    3. If roots match → replicas are identical, no sync needed
    4. If not → walk tree to find divergent keys, sync only those
    """

    def __init__(self):
        self.root: Optional[MerkleNode] = None
        self._leaf_count = 0

    @staticmethod
    def _hash(data: str) -> str:
        """Hash a string using SHA-256."""
        return hashlib.sha256(data.encode()).hexdigest()

    def build(self, data: dict[str, bytes]) -> None:
        """
        Build the Merkle tree from key-value pairs.

        Leaves are hashes of individual key-value pairs.
        Internal nodes are hashes of their children concatenated.
        """
        if not data:
            self.root = None
            self._leaf_count = 0
            return

        # Sort keys for deterministic tree structure
        sorted_keys = sorted(data.keys())
        leaves = []

        for key in sorted_keys:
            value_hash = self._hash(f"{key}:{data[key].hex()}")
            leaf = MerkleNode(
                hash_value=value_hash,
                key=key,
                is_leaf=True,
            )
            leaves.append(leaf)

        self._leaf_count = len(leaves)
        self.root = self._build_tree(leaves)

    def _build_tree(self, nodes: list[MerkleNode]) -> MerkleNode:
        """Recursively build tree from bottom up."""
        if len(nodes) == 1:
            return nodes[0]

        parents = []
        for i in range(0, len(nodes), 2):
            left = nodes[i]
            right = nodes[i + 1] if i + 1 < len(nodes) else left

            parent_hash = self._hash(left.hash_value + right.hash_value)
            parent = MerkleNode(
                hash_value=parent_hash,
                left=left,
                right=right if right is not left else None,
            )
            parents.append(parent)

        return self._build_tree(parents)

    def get_root_hash(self) -> Optional[str]:
        """
        Return root hash for quick comparison.

        Paper §4.7: "if the hash values of the root of two trees are
        equal, then the values of the leaf nodes in the tree are equal
        and the nodes require no synchronization."
        """
        return self.root.hash_value if self.root else None

    def diff(self, other: 'MerkleTree') -> list[str]:
        """
        Compare trees and return list of keys that differ.

        Paper §4.7: "the nodes may exchange the hash values of children
        and the process continues until it reaches the leaves of the trees,
        at which point the hosts can identify the keys that are 'out of sync'."
        """
        if self.root is None and other.root is None:
            return []
        if self.root is None or other.root is None:
            # One is empty — all keys differ
            return self._get_all_keys(self.root or other.root)
        if self.root.hash_value == other.root.hash_value:
            return []

        return self._diff_nodes(self.root, other.root)

    def _diff_nodes(
        self, node1: Optional[MerkleNode], node2: Optional[MerkleNode]
    ) -> list[str]:
        """Recursively find differing leaf keys."""
        if node1 is None and node2 is None:
            return []

        if node1 is None:
            return self._get_all_keys(node2)
        if node2 is None:
            return self._get_all_keys(node1)

        # If hashes match, subtrees are identical
        if node1.hash_value == node2.hash_value:
            return []

        # Both are leaves — they differ
        if node1.is_leaf and node2.is_leaf:
            keys = []
            if node1.key:
                keys.append(node1.key)
            if node2.key and node2.key != node1.key:
                keys.append(node2.key)
            return keys

        # One is leaf, other is not — collect all differing
        if node1.is_leaf or node2.is_leaf:
            return self._get_all_keys(node1) + self._get_all_keys(node2)

        # Both internal — recurse into children
        left_diff = self._diff_nodes(node1.left, node2.left)
        right_diff = self._diff_nodes(node1.right, node2.right)
        return left_diff + right_diff

    def _get_all_keys(self, node: Optional[MerkleNode]) -> list[str]:
        """Collect all leaf keys from a subtree."""
        if node is None:
            return []
        if node.is_leaf:
            return [node.key] if node.key else []
        return self._get_all_keys(node.left) + self._get_all_keys(node.right)

    def get_tree_structure(self, max_depth: int = 6) -> dict:
        """Serialize tree structure for frontend visualization."""
        return self._serialize_node(self.root, 0, max_depth)

    def _serialize_node(
        self, node: Optional[MerkleNode], depth: int, max_depth: int
    ) -> Optional[dict]:
        if node is None or depth > max_depth:
            return None

        result = {
            "hash": node.hash_value[:12],  # Truncate for display
            "is_leaf": node.is_leaf,
            "key": node.key,
        }

        if not node.is_leaf:
            result["left"] = self._serialize_node(node.left, depth + 1, max_depth)
            result["right"] = self._serialize_node(node.right, depth + 1, max_depth)

        return result
