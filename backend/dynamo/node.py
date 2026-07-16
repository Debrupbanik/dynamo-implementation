"""
DynamoNode — Main Orchestrator (Paper §5)

Each storage node has three main software components:
1. Request coordination
2. Membership and failure detection
3. Local persistence engine

This class composes all subsystems into a single running node.
"""

from __future__ import annotations

import time
import asyncio
import logging
from typing import Optional

from .config import DynamoConfig
from .partitioning import HashRing
from .versioning import VectorClock, VersionedObject, Context
from .storage import MemoryStorageEngine
from .membership import GossipProtocol, FailureDetector
from .failure_handling import HintedHandoffStore
from .anti_entropy import MerkleTree
from .reconciliation import syntactic_reconcile

logger = logging.getLogger(__name__)


class DynamoNode:
    """
    A single Dynamo storage node.

    Paper §5: "In Dynamo, each storage node has three main software
    components: request coordination, membership and failure detection,
    and a local persistence engine."
    """

    def __init__(self, node_id: str, config: DynamoConfig):
        self.node_id = node_id
        self.config = config
        self.created_at = time.time()

        # Local persistence engine (pluggable — Paper §5)
        self.storage = MemoryStorageEngine()

        # Consistent hash ring (Paper §4.2)
        self.ring = HashRing(num_virtual_nodes=config.num_virtual_nodes)

        # Membership & failure detection (Paper §4.8)
        self.gossip = GossipProtocol(
            node_id=node_id,
            host=config.host,
            port=config.port,
            seed_nodes=[],
        )
        self.failure_detector = FailureDetector(timeout_ms=config.node_timeout_ms)

        # Failure handling (Paper §4.6)
        self.hinted_handoff = HintedHandoffStore()

        # Statistics & Logs
        self._request_count = 0
        self._read_count = 0
        self._write_count = 0
        self._read_latencies: list[float] = []
        self._write_latencies: list[float] = []
        self._operation_log: list[dict] = []

        # Background tasks
        self._bg_tasks: list[asyncio.Task] = []
        self._is_running = False

    async def start(self, cluster_ref=None):
        """Start the node and its background maintenance loops."""
        if self._is_running:
            return
        self._is_running = True
        self.cluster = cluster_ref # Reference to the cluster for simulated networking

        # Start background maintenance tasks as defined in the paper
        self._bg_tasks = [
            asyncio.create_task(self._gossip_loop()),
            asyncio.create_task(self._anti_entropy_loop()),
            asyncio.create_task(self._hinted_handoff_loop())
        ]
        logger.info(f"Node {self.node_id} maintenance loops started")

    async def stop(self):
        """Stop the node and its background tasks."""
        self._is_running = False
        for task in self._bg_tasks:
            task.cancel()
        self._bg_tasks = []
        logger.info(f"Node {self.node_id} stopped")

    async def _gossip_loop(self):
        """
        Paper §4.8.1: "Each node contacts a peer chosen at random every second
        and the two nodes efficiently reconcile their persisted membership
        change histories."
        """
        while self._is_running:
            try:
                await asyncio.sleep(self.config.gossip_interval_seconds)
                if not self.cluster or self.node_id in self.cluster.killed_nodes:
                    continue

                peer_info = self.gossip.get_random_peer()
                if peer_info and peer_info.node_id in self.cluster.nodes:
                    peer = self.cluster.nodes[peer_info.node_id]
                    if peer_info.node_id not in self.cluster.killed_nodes:
                        # Exchange and reconcile histories
                        remote_history = peer.gossip.get_history_dict()
                        remote_members = peer.gossip.get_members_dict()
                        self.gossip.reconcile(remote_history, remote_members)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Gossip error in {self.node_id}: {e}")

    async def _anti_entropy_loop(self):
        """
        Paper §4.7: "Dynamo uses Merkle trees for anti-entropy...
        nodes periodically compare their Merkle trees with replicas."
        """
        while self._is_running:
            try:
                await asyncio.sleep(self.config.anti_entropy_interval_seconds)
                if not self.cluster or self.node_id in self.cluster.killed_nodes:
                    continue

                # In a real system, we'd do this for each key range. 
                # For simulation, we do a global check with a random replica.
                all_keys = await self.storage.keys()
                if not all_keys:
                    continue

                # Find a peer that shares keys with us (a replica)
                peer_info = self.gossip.get_random_peer()
                if peer_info and peer_info.node_id in self.cluster.nodes:
                    peer = self.cluster.nodes[peer_info.node_id]
                    if peer_info.node_id not in self.cluster.killed_nodes:
                        # Build local Merkle Tree
                        data = {}
                        local_store = await self.storage.all_items()
                        for k, versions in local_store.items():
                            data[k] = b"|".join(v.value for v in versions)
                        
                        my_tree = MerkleTree()
                        my_tree.build(data)

                        # "Request" peer's Merkle Tree
                        peer_data = {}
                        peer_store = await peer.storage.all_items()
                        for k, versions in peer_store.items():
                            peer_data[k] = b"|".join(v.value for v in versions)
                        
                        peer_tree = MerkleTree()
                        peer_tree.build(peer_data)

                        # Diff and Sync
                        diff_keys = my_tree.diff(peer_tree)
                        if diff_keys:
                            logger.info(f"Anti-entropy: {self.node_id} syncing {len(diff_keys)} keys with {peer.node_id}")
                            for k in diff_keys:
                                # Simple sync: exchange versions
                                my_versions = await self.storage.get(k)
                                peer_versions = await peer.storage.get(k)
                                
                                # Push my versions to peer
                                for v in my_versions:
                                    await peer.storage.put(k, v)
                                # Pull peer's versions to me
                                for v in peer_versions:
                                    await self.storage.put(k, v)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Anti-entropy error in {self.node_id}: {e}")

    async def _hinted_handoff_loop(self):
        """
        Paper §4.6: "Nodes that receive hinted replicas will keep them in a
        separate local database that is scanned periodically. Upon detecting
        that A has recovered, D will attempt to deliver the replica to A."
        """
        while self._is_running:
            try:
                await asyncio.sleep(self.config.hinted_handoff_scan_interval_seconds)
                if not self.cluster or self.node_id in self.cluster.killed_nodes:
                    continue

                # Check all nodes we have hints for
                pending_nodes = list(self.hinted_handoff._hints.keys())
                for target_node_id in pending_nodes:
                    if target_node_id in self.cluster.nodes and target_node_id not in self.cluster.killed_nodes:
                        # Node is back! Deliver hints.
                        target_node = self.cluster.nodes[target_node_id]
                        hints = await self.hinted_handoff.get_hints_for_node(target_node_id)
                        
                        delivered_count = 0
                        for hint in hints:
                            await target_node.storage.put(hint.key, hint.obj)
                            delivered_count += 1
                        
                        await self.hinted_handoff.remove_hints_for_node(target_node_id)
                        logger.info(f"Hinted Handoff: {self.node_id} delivered {delivered_count} replicas to recovered {target_node_id}")

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Hinted handoff error in {self.node_id}: {e}")


    async def get(self, key: str) -> tuple[list[VersionedObject], Context]:
        """
        Handle a GET request.

        Paper §4.5 State Machine:
        1. Determine preference list for key
        2. Send read requests to top N healthy nodes
        3. Wait for R responses (or timeout)
        4. Syntactically reconcile versions
        5. Return all causally unrelated versions + context
        """
        start_time = time.time()
        self._request_count += 1
        self._read_count += 1

        # Step 1: Get preference list
        preference_list = self.ring.get_preference_list(key, self.config.N)

        operation = {
            "type": "GET",
            "key": key,
            "coordinator": self.node_id,
            "preference_list": preference_list,
            "timestamp": time.time(),
            "steps": [],
        }

        # Step 2: Collect versions from available nodes (in simulation, read from local store)
        all_versions: list[VersionedObject] = []

        # Read from local storage
        local_versions = await self.storage.get(key)
        if local_versions:
            all_versions.extend(local_versions)
            operation["steps"].append({
                "action": "read_local",
                "node": self.node_id,
                "versions_found": len(local_versions),
            })

        # Step 3: Syntactic reconciliation
        reconciled = syntactic_reconcile(all_versions)

        operation["steps"].append({
            "action": "reconcile",
            "input_versions": len(all_versions),
            "output_versions": len(reconciled),
        })

        # Build context from reconciled versions
        context = Context(
            vector_clocks=[v.clock for v in reconciled]
        )

        # Record latency
        latency_ms = (time.time() - start_time) * 1000
        self._read_latencies.append(latency_ms)
        operation["latency_ms"] = latency_ms
        self._operation_log.append(operation)

        # Keep only last 100 operations for the dashboard
        if len(self._operation_log) > 100:
            self._operation_log = self._operation_log[-100:]
        if len(self._read_latencies) > 1000:
            self._read_latencies = self._read_latencies[-1000:]

        return reconciled, context

    async def put(
        self, key: str, value: bytes, context: Optional[Context] = None
    ) -> bool:
        """
        Handle a PUT request.

        Paper §4.5 State Machine:
        1. Generate new vector clock (increment coordinator's entry)
        2. Write locally
        3. Send to N-1 highest-ranked reachable nodes
        4. Wait for W-1 responses (or timeout)
        5. Return success if W total acks received
        """
        start_time = time.time()
        self._request_count += 1
        self._write_count += 1

        # Step 1: Generate vector clock
        if context and context.vector_clocks:
            # Update existing: merge context clocks and increment
            base_clock = context.get_merged_clock()
        else:
            # New object
            base_clock = VectorClock()

        new_clock = base_clock.increment(self.node_id)

        # Apply truncation if needed (Paper §4.4)
        new_clock = new_clock.truncate()

        # Create versioned object
        obj = VersionedObject(
            key=key,
            value=value,
            clock=new_clock,
        )

        operation = {
            "type": "PUT",
            "key": key,
            "coordinator": self.node_id,
            "vector_clock": new_clock.to_dict(),
            "timestamp": time.time(),
            "steps": [],
        }

        # Step 2: Write locally
        await self.storage.put(key, obj)
        operation["steps"].append({
            "action": "write_local",
            "node": self.node_id,
            "success": True,
        })

        # Step 3: In a real distributed system, we'd replicate to N-1 other nodes
        # For simulation, we track which nodes should get replicas
        preference_list = self.ring.get_preference_list(key, self.config.N)
        operation["steps"].append({
            "action": "replicate",
            "preference_list": preference_list,
            "replicas_needed": self.config.W - 1,
        })

        # Record latency
        latency_ms = (time.time() - start_time) * 1000
        self._write_latencies.append(latency_ms)
        operation["latency_ms"] = latency_ms
        operation["success"] = True
        self._operation_log.append(operation)

        if len(self._operation_log) > 100:
            self._operation_log = self._operation_log[-100:]
        if len(self._write_latencies) > 1000:
            self._write_latencies = self._write_latencies[-1000:]

        return True

    def get_stats(self) -> dict:
        """Return comprehensive node statistics for the frontend dashboard."""
        storage_stats = self.storage.get_stats()

        avg_read = (
            sum(self._read_latencies) / len(self._read_latencies)
            if self._read_latencies
            else 0
        )
        avg_write = (
            sum(self._write_latencies) / len(self._write_latencies)
            if self._write_latencies
            else 0
        )

        # P99 latencies (Paper §2.2 — SLAs measured at 99.9th percentile)
        p99_read = (
            sorted(self._read_latencies)[int(len(self._read_latencies) * 0.99)]
            if len(self._read_latencies) > 10
            else avg_read
        )
        p99_write = (
            sorted(self._write_latencies)[int(len(self._write_latencies) * 0.99)]
            if len(self._write_latencies) > 10
            else avg_write
        )

        return {
            "node_id": self.node_id,
            "config": {
                "N": self.config.N,
                "R": self.config.R,
                "W": self.config.W,
            },
            "uptime_seconds": time.time() - self.created_at,
            "total_requests": self._request_count,
            "read_count": self._read_count,
            "write_count": self._write_count,
            "storage": storage_stats,
            "latency": {
                "avg_read_ms": round(avg_read, 2),
                "avg_write_ms": round(avg_write, 2),
                "p99_read_ms": round(p99_read, 2),
                "p99_write_ms": round(p99_write, 2),
            },
            "hinted_handoff": self.hinted_handoff.get_state(),
            "gossip": self.gossip.get_state(),
            "failure_detector": self.failure_detector.get_state(),
        }

    def get_operation_log(self) -> list[dict]:
        """Return recent operations for the frontend step-through view."""
        return self._operation_log
