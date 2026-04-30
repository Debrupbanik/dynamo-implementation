"""
Dynamo Cluster API Server

HTTP API that manages a simulated multi-node Dynamo cluster.
Provides endpoints for:
- Cluster management (add/remove/kill nodes)
- Key-value operations (get/put through any node)
- Visualization data (ring state, gossip, Merkle trees, etc.)
- Chaos engineering (simulate failures, partitions)

This is the bridge between the Dynamo backend and the Next.js frontend.
"""

import json
import time
import asyncio
import logging
from aiohttp import web
from aiohttp.web import middleware

from dynamo.config import DynamoConfig
from dynamo.node import DynamoNode
from dynamo.partitioning import HashRing
from dynamo.versioning import VectorClock, VersionedObject, Context
from dynamo.membership import FailureDetector
from dynamo.anti_entropy import MerkleTree
from dynamo.reconciliation import syntactic_reconcile

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DynamoCluster:
    """
    Manages a simulated cluster of DynamoNode instances.
    All nodes run in the same process for demonstration purposes.
    """

    def __init__(self, config: DynamoConfig | None = None):
        self.config = config or DynamoConfig()
        self.nodes: dict[str, DynamoNode] = {}
        self.ring = HashRing(num_virtual_nodes=self.config.num_virtual_nodes)
        self.failure_detector = FailureDetector()
        self.killed_nodes: set[str] = set()  # Nodes that are "down"
        self._event_log: list[dict] = []  # Cluster-wide event log

    def add_node(self, node_id: str) -> DynamoNode:
        """Add a new node to the cluster."""
        node_config = DynamoConfig(
            N=self.config.N,
            R=self.config.R,
            W=self.config.W,
            num_virtual_nodes=self.config.num_virtual_nodes,
        )
        node = DynamoNode(node_id=node_id, config=node_config)

        # Add to hash ring
        tokens = self.ring.add_node(node_id)
        node.ring = self.ring  # Share the ring

        # Register in gossip
        for existing_node in self.nodes.values():
            existing_node.gossip.handle_join(
                node_id, "127.0.0.1", 8000, tokens
            )
            node.gossip.handle_join(
                existing_node.node_id, "127.0.0.1", 8000,
                self.ring._nodes.get(existing_node.node_id, [])
            )

        # Register in failure detector
        self.failure_detector.register_node(node_id)
        self.failure_detector.mark_alive(node_id)

        self.nodes[node_id] = node

        self._log_event("node_added", {
            "node_id": node_id,
            "token_count": len(tokens),
        })

        logger.info(f"Node {node_id} added to cluster ({len(self.nodes)} total)")
        return node

    def remove_node(self, node_id: str) -> bool:
        """Permanently remove a node from the cluster."""
        if node_id not in self.nodes:
            return False

        self.ring.remove_node(node_id)
        del self.nodes[node_id]
        self.killed_nodes.discard(node_id)

        # Notify other nodes via gossip
        for node in self.nodes.values():
            node.gossip.handle_leave(node_id)

        self._log_event("node_removed", {"node_id": node_id})
        logger.info(f"Node {node_id} removed from cluster")
        return True

    def kill_node(self, node_id: str) -> bool:
        """Simulate a node failure (node stays in ring but is unreachable)."""
        if node_id not in self.nodes:
            return False

        self.killed_nodes.add(node_id)
        self.failure_detector.mark_failed(node_id)
        self.failure_detector.mark_failed(node_id)
        self.failure_detector.mark_failed(node_id)  # Exceed threshold

        self._log_event("node_killed", {"node_id": node_id})
        logger.info(f"Node {node_id} killed (simulated failure)")
        return True

    def revive_node(self, node_id: str) -> bool:
        """Simulate a node recovery."""
        if node_id not in self.nodes:
            return False

        self.killed_nodes.discard(node_id)
        self.failure_detector.mark_alive(node_id)

        self._log_event("node_revived", {"node_id": node_id})
        logger.info(f"Node {node_id} revived")
        return True

    def _get_coordinator(self, key: str) -> DynamoNode | None:
        """
        Find the coordinator for a key.

        Paper §4.5: "Typically, this is the first among the top N nodes
        in the preference list."

        With sloppy quorum: skip killed nodes.
        """
        preference_list = self.ring.get_preference_list(key, self.config.N)

        for node_id in preference_list:
            if node_id not in self.killed_nodes and node_id in self.nodes:
                return self.nodes[node_id]

        # Sloppy quorum: try any alive node
        for node_id, node in self.nodes.items():
            if node_id not in self.killed_nodes:
                return node

        return None

    def _get_healthy_preference_list(self, key: str) -> list[str]:
        """
        Paper §4.6: Sloppy quorum — walk the ring, skip failed nodes,
        pick first N healthy nodes.
        """
        all_nodes = self.ring.get_preference_list(
            key, len(self.nodes)
        )
        healthy = [
            n for n in all_nodes
            if n not in self.killed_nodes
        ]
        return healthy[:self.config.N]

    async def get(self, key: str) -> dict:
        """Execute a GET operation through the cluster."""
        coordinator = self._get_coordinator(key)
        if not coordinator:
            return {"error": "No available nodes", "key": key}

        healthy_list = self._get_healthy_preference_list(key)
        original_list = self.ring.get_preference_list(key, self.config.N)

        # Collect versions from all healthy replica nodes
        all_versions: list[VersionedObject] = []
        responding_nodes = []

        for node_id in healthy_list:
            if node_id in self.nodes:
                versions = await self.nodes[node_id].storage.get(key)
                if versions:
                    all_versions.extend(versions)
                    responding_nodes.append(node_id)

        # Check quorum (Paper §4.5: need R responses)
        if len(responding_nodes) < self.config.R and all_versions:
            pass  # Still return what we have — availability over consistency

        # Syntactic reconciliation
        reconciled = syntactic_reconcile(all_versions)

        # Build context
        context = Context(vector_clocks=[v.clock for v in reconciled])

        # Log the operation on coordinator
        coordinator._read_count += 1
        coordinator._request_count += 1

        return {
            "key": key,
            "values": [v.to_dict() for v in reconciled],
            "context": context.to_dict(),
            "coordinator": coordinator.node_id,
            "preference_list": original_list,
            "healthy_preference_list": healthy_list,
            "responding_nodes": responding_nodes,
            "version_count": len(reconciled),
            "has_conflict": len(reconciled) > 1,
            "quorum_met": len(responding_nodes) >= self.config.R,
        }

    async def put(self, key: str, value: str, context_data: dict | None = None) -> dict:
        """Execute a PUT operation through the cluster with replication."""
        coordinator = self._get_coordinator(key)
        if not coordinator:
            return {"error": "No available nodes", "key": key}

        # Parse context
        context = Context.from_dict(context_data) if context_data else None

        # Generate vector clock on coordinator
        if context and context.vector_clocks:
            base_clock = context.get_merged_clock()
        else:
            base_clock = VectorClock()

        new_clock = base_clock.increment(coordinator.node_id).truncate()

        obj = VersionedObject(
            key=key,
            value=value.encode("utf-8"),
            clock=new_clock,
        )

        # Write to coordinator locally
        await coordinator.storage.put(key, obj)
        coordinator._write_count += 1
        coordinator._request_count += 1

        # Replicate to N-1 other healthy nodes (sloppy quorum)
        healthy_list = self._get_healthy_preference_list(key)
        original_list = self.ring.get_preference_list(key, self.config.N)
        replicated_to = [coordinator.node_id]
        hinted = []

        for node_id in healthy_list:
            if node_id == coordinator.node_id:
                continue
            if len(replicated_to) >= self.config.N:
                break

            if node_id in self.killed_nodes:
                # Hinted handoff — store on next healthy node
                continue

            if node_id in self.nodes:
                await self.nodes[node_id].storage.put(key, obj)
                replicated_to.append(node_id)

        # Handle hinted handoff for killed nodes in preference list
        for node_id in original_list:
            if node_id in self.killed_nodes and node_id not in replicated_to:
                # Store hint on coordinator
                await coordinator.hinted_handoff.store_hint(node_id, key, obj)
                hinted.append(node_id)

        self._log_event("put", {
            "key": key,
            "coordinator": coordinator.node_id,
            "replicated_to": replicated_to,
            "hinted_for": hinted,
        })

        return {
            "key": key,
            "success": len(replicated_to) >= self.config.W,
            "coordinator": coordinator.node_id,
            "vector_clock": new_clock.to_dict(),
            "preference_list": original_list,
            "healthy_preference_list": healthy_list,
            "replicated_to": replicated_to,
            "hinted_handoff_for": hinted,
            "quorum_met": len(replicated_to) >= self.config.W,
            "context": Context(vector_clocks=[new_clock]).to_dict(),
        }

    async def deliver_hints(self, node_id: str) -> dict:
        """Deliver hinted handoff replicas when a node recovers."""
        if node_id in self.killed_nodes:
            return {"error": f"Node {node_id} is still down"}

        delivered = 0
        for other_node in self.nodes.values():
            hints = await other_node.hinted_handoff.get_hints_for_node(node_id)
            for hint in hints:
                if node_id in self.nodes:
                    await self.nodes[node_id].storage.put(hint.key, hint.obj)
                    delivered += 1
            await other_node.hinted_handoff.remove_hints_for_node(node_id)

        self._log_event("hints_delivered", {
            "node_id": node_id,
            "count": delivered,
        })

        return {"node_id": node_id, "hints_delivered": delivered}

    def get_ring_visualization(self) -> dict:
        """Get full ring state for the frontend hash ring visualization."""
        ring_state = self.ring.get_ring_state()
        ring_state["killed_nodes"] = list(self.killed_nodes)

        # Add node status
        for node_id in ring_state["nodes"]:
            ring_state["nodes"][node_id]["status"] = (
                "dead" if node_id in self.killed_nodes else "alive"
            )

        return ring_state

    def get_cluster_state(self) -> dict:
        """Get comprehensive cluster state for the frontend dashboard."""
        node_stats = {}
        for node_id, node in self.nodes.items():
            stats = node.get_stats()
            stats["is_alive"] = node_id not in self.killed_nodes
            node_stats[node_id] = stats

        return {
            "config": {
                "N": self.config.N,
                "R": self.config.R,
                "W": self.config.W,
                "virtual_nodes": self.config.num_virtual_nodes,
            },
            "node_count": len(self.nodes),
            "alive_count": len(self.nodes) - len(self.killed_nodes),
            "killed_count": len(self.killed_nodes),
            "nodes": node_stats,
            "ring": self.get_ring_visualization(),
            "events": self._event_log[-50:],
        }

    def build_merkle_trees(self) -> dict:
        """Build Merkle trees for all nodes and find differences."""
        trees = {}
        comparisons = []

        for node_id, node in self.nodes.items():
            if node_id in self.killed_nodes:
                continue

            # Build a simple tree from the node's stored data
            # (synchronous since MemoryStorageEngine is fast)
            import asyncio
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # We're inside an async context — access storage directly
                data = {}
                for key, versions in node.storage._store.items():
                    for v in versions:
                        data[key] = v.value

                tree = MerkleTree()
                tree.build(data)
                trees[node_id] = {
                    "root_hash": tree.get_root_hash(),
                    "structure": tree.get_tree_structure(max_depth=4),
                    "key_count": len(data),
                }

        # Compare trees between replica pairs
        node_ids = [n for n in self.nodes if n not in self.killed_nodes]
        for i, n1 in enumerate(node_ids):
            for n2 in node_ids[i+1:]:
                if n1 in trees and n2 in trees:
                    match = trees[n1]["root_hash"] == trees[n2]["root_hash"]
                    comparisons.append({
                        "node_a": n1,
                        "node_b": n2,
                        "root_hash_a": trees[n1]["root_hash"][:16] if trees[n1]["root_hash"] else None,
                        "root_hash_b": trees[n2]["root_hash"][:16] if trees[n2]["root_hash"] else None,
                        "in_sync": match,
                    })

        return {
            "trees": trees,
            "comparisons": comparisons,
        }

    def get_vector_clock_history(self, key: str) -> dict:
        """Get version history for a key across all nodes (for timeline viz)."""
        history = {}
        for node_id, node in self.nodes.items():
            versions_in_store = []
            for stored_key, versions in node.storage._store.items():
                if stored_key == key:
                    for v in versions:
                        versions_in_store.append(v.to_dict())
            if versions_in_store:
                history[node_id] = versions_in_store

        return {
            "key": key,
            "versions_by_node": history,
            "total_versions": sum(len(v) for v in history.values()),
        }

    def _log_event(self, event_type: str, data: dict):
        """Log a cluster event for the frontend."""
        self._event_log.append({
            "type": event_type,
            "data": data,
            "timestamp": time.time(),
        })
        if len(self._event_log) > 200:
            self._event_log = self._event_log[-200:]


# ============================================================
# HTTP API Server
# ============================================================

cluster = DynamoCluster()


@middleware
async def cors_middleware(request, handler):
    """CORS middleware for Next.js frontend."""
    if request.method == "OPTIONS":
        response = web.Response()
    else:
        try:
            response = await handler(request)
        except web.HTTPException as e:
            response = web.json_response({"error": str(e)}, status=e.status)
        except Exception as e:
            logger.exception("Request handler error")
            response = web.json_response({"error": str(e)}, status=500)

    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response


# --- Cluster Management ---

async def get_cluster_state(request):
    """GET /api/cluster — Full cluster state for dashboard."""
    return web.json_response(cluster.get_cluster_state())


async def update_config(request):
    """POST /api/cluster/config — Update N, R, W parameters."""
    data = await request.json()
    if "N" in data:
        cluster.config.N = int(data["N"])
    if "R" in data:
        cluster.config.R = int(data["R"])
    if "W" in data:
        cluster.config.W = int(data["W"])

    # Update config on all nodes
    for node in cluster.nodes.values():
        node.config.N = cluster.config.N
        node.config.R = cluster.config.R
        node.config.W = cluster.config.W

    return web.json_response({
        "success": True,
        "config": {"N": cluster.config.N, "R": cluster.config.R, "W": cluster.config.W},
    })


# --- Node Management ---

async def add_node(request):
    """POST /api/nodes — Add a new node to the cluster."""
    data = await request.json()
    node_id = data.get("node_id", f"node_{len(cluster.nodes) + 1}")

    if node_id in cluster.nodes:
        return web.json_response({"error": f"Node {node_id} already exists"}, status=400)

    node = cluster.add_node(node_id)
    return web.json_response({
        "success": True,
        "node_id": node_id,
        "token_count": len(cluster.ring._nodes.get(node_id, [])),
        "cluster_size": len(cluster.nodes),
    })


async def remove_node(request):
    """DELETE /api/nodes/{node_id} — Permanently remove a node."""
    node_id = request.match_info["node_id"]
    success = cluster.remove_node(node_id)
    return web.json_response({"success": success, "node_id": node_id})


async def kill_node(request):
    """POST /api/nodes/{node_id}/kill — Simulate node failure."""
    node_id = request.match_info["node_id"]
    success = cluster.kill_node(node_id)
    return web.json_response({"success": success, "node_id": node_id, "status": "killed"})


async def revive_node(request):
    """POST /api/nodes/{node_id}/revive — Simulate node recovery."""
    node_id = request.match_info["node_id"]
    success = cluster.revive_node(node_id)

    # Deliver hinted handoff replicas
    hint_result = {}
    if success:
        hint_result = await cluster.deliver_hints(node_id)

    return web.json_response({
        "success": success,
        "node_id": node_id,
        "status": "alive",
        "hints_delivered": hint_result.get("hints_delivered", 0),
    })


async def get_node_stats(request):
    """GET /api/nodes/{node_id} — Get detailed node statistics."""
    node_id = request.match_info["node_id"]
    if node_id not in cluster.nodes:
        return web.json_response({"error": "Node not found"}, status=404)

    stats = cluster.nodes[node_id].get_stats()
    stats["is_alive"] = node_id not in cluster.killed_nodes
    return web.json_response(stats)


# --- Key-Value Operations ---

async def get_key(request):
    """GET /api/data/{key} — Read a key from the cluster."""
    key = request.match_info["key"]
    result = await cluster.get(key)
    return web.json_response(result)


async def put_key(request):
    """PUT /api/data/{key} — Write a key to the cluster."""
    key = request.match_info["key"]
    data = await request.json()
    value = data.get("value", "")
    context = data.get("context", None)

    result = await cluster.put(key, value, context)
    return web.json_response(result)


# --- Visualization Data ---

async def get_ring_state(request):
    """GET /api/ring — Hash ring visualization data."""
    return web.json_response(cluster.get_ring_visualization())


async def get_key_placement(request):
    """GET /api/ring/key/{key} — Where a key is placed on the ring."""
    key = request.match_info["key"]
    placement = cluster.ring.get_key_placement(key, cluster.config.N)
    placement["killed_nodes"] = [
        n for n in placement["preference_list"] if n in cluster.killed_nodes
    ]
    placement["healthy_list"] = cluster._get_healthy_preference_list(key)
    return web.json_response(placement)


async def get_merkle_state(request):
    """GET /api/merkle — Merkle tree comparison state."""
    return web.json_response(cluster.build_merkle_trees())


async def get_vector_clock_history(request):
    """GET /api/versions/{key} — Version history for a key."""
    key = request.match_info["key"]
    return web.json_response(cluster.get_vector_clock_history(key))


async def get_gossip_state(request):
    """GET /api/gossip — Gossip protocol state for all nodes."""
    gossip_states = {}
    for node_id, node in cluster.nodes.items():
        gossip_states[node_id] = node.gossip.get_state()
    return web.json_response({
        "nodes": gossip_states,
        "alive_count": len(cluster.nodes) - len(cluster.killed_nodes),
    })


async def get_events(request):
    """GET /api/events — Cluster event log."""
    return web.json_response({"events": cluster._event_log[-50:]})


async def get_all_keys(request):
    """GET /api/data — List all keys across the cluster."""
    all_keys: set[str] = set()
    for node in cluster.nodes.values():
        for key in node.storage._store.keys():
            all_keys.add(key)

    return web.json_response({"keys": sorted(all_keys), "count": len(all_keys)})


# --- App Setup ---

def create_app() -> web.Application:
    app = web.Application(middlewares=[cors_middleware])

    # Cluster management
    app.router.add_get("/api/cluster", get_cluster_state)
    app.router.add_post("/api/cluster/config", update_config)

    # Node management
    app.router.add_post("/api/nodes", add_node)
    app.router.add_delete("/api/nodes/{node_id}", remove_node)
    app.router.add_post("/api/nodes/{node_id}/kill", kill_node)
    app.router.add_post("/api/nodes/{node_id}/revive", revive_node)
    app.router.add_get("/api/nodes/{node_id}", get_node_stats)

    # Key-Value operations
    app.router.add_get("/api/data", get_all_keys)
    app.router.add_get("/api/data/{key}", get_key)
    app.router.add_put("/api/data/{key}", put_key)

    # Visualization
    app.router.add_get("/api/ring", get_ring_state)
    app.router.add_get("/api/ring/key/{key}", get_key_placement)
    app.router.add_get("/api/merkle", get_merkle_state)
    app.router.add_get("/api/versions/{key}", get_vector_clock_history)
    app.router.add_get("/api/gossip", get_gossip_state)
    app.router.add_get("/api/events", get_events)

    return app


if __name__ == "__main__":
    import os

    app = create_app()

    # Bootstrap a default cluster with 5 nodes
    for i in range(5):
        node_id = f"node_{chr(65 + i)}"  # node_A, node_B, ...
        cluster.add_node(node_id)

    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", 8001))

    logger.info(f"Starting Dynamo API server on http://{host}:{port}")
    logger.info(f"Cluster initialized with {len(cluster.nodes)} nodes")
    web.run_app(app, host=host, port=port)
