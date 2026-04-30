"""
Dynamo Configuration — Tunable Parameters (Paper §4.5, §6)

The paper's common production configuration is (N=3, R=2, W=2).
These values are chosen to meet the necessary levels of performance,
durability, consistency, and availability SLAs.
"""

from dataclasses import dataclass, field


@dataclass
class DynamoConfig:
    # === Core Quorum Parameters (Paper Table 1, §4.5) ===
    N: int = 3  # Number of replicas per key
    R: int = 2  # Minimum nodes for successful read
    W: int = 2  # Minimum nodes for successful write
    # Invariant: R + W > N → quorum-like consistency

    # === Consistent Hashing (Paper §4.2) ===
    num_virtual_nodes: int = 150  # Virtual nodes (tokens) per physical node
    hash_space_size: int = 2**128  # MD5 produces 128-bit hashes

    # === Timeouts (Paper §2.2 — 99.9% within 300ms SLA) ===
    read_timeout_ms: int = 300
    write_timeout_ms: int = 300
    node_timeout_ms: int = 2000  # Failure detection timeout

    # === Vector Clocks (Paper §4.4) ===
    vector_clock_truncation_threshold: int = 10  # Max (node, counter) pairs

    # === Gossip Protocol (Paper §4.8) ===
    gossip_interval_seconds: float = 1.0  # Gossip every 1 second
    seed_nodes: list[str] = field(default_factory=list)

    # === Hinted Handoff (Paper §4.6) ===
    hinted_handoff_scan_interval_seconds: float = 5.0

    # === Anti-Entropy (Paper §4.7) ===
    anti_entropy_interval_seconds: float = 30.0
    merkle_tree_branch_factor: int = 2  # Binary Merkle tree

    # === Networking ===
    host: str = "127.0.0.1"
    port: int = 8000

    # === Write Buffer (Paper §6.1) ===
    write_buffer_size: int = 1000  # Objects buffered in memory
    write_buffer_flush_interval_seconds: float = 5.0
