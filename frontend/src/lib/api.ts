const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8001";

async function request(path: string, options?: RequestInit) {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...options?.headers },
  });
  return res.json();
}

export const api = {
  // Cluster
  getClusterState: () => request("/api/cluster"),
  updateConfig: (config: { N?: number; R?: number; W?: number }) =>
    request("/api/cluster/config", {
      method: "POST",
      body: JSON.stringify(config),
    }),

  // Nodes
  addNode: (nodeId: string) =>
    request("/api/nodes", {
      method: "POST",
      body: JSON.stringify({ node_id: nodeId }),
    }),
  removeNode: (nodeId: string) =>
    request(`/api/nodes/${nodeId}`, { method: "DELETE" }),
  killNode: (nodeId: string) =>
    request(`/api/nodes/${nodeId}/kill`, { method: "POST" }),
  reviveNode: (nodeId: string) =>
    request(`/api/nodes/${nodeId}/revive`, { method: "POST" }),
  getNodeStats: (nodeId: string) => request(`/api/nodes/${nodeId}`),

  // Data operations
  getAllKeys: () => request("/api/data"),
  getKey: (key: string) => request(`/api/data/${key}`),
  putKey: (key: string, value: string, context?: unknown) =>
    request(`/api/data/${key}`, {
      method: "PUT",
      body: JSON.stringify({ value, context }),
    }),

  // Visualization
  getRingState: () => request("/api/ring"),
  getKeyPlacement: (key: string) => request(`/api/ring/key/${key}`),
  getMerkleState: () => request("/api/merkle"),
  getVersionHistory: (key: string) => request(`/api/versions/${key}`),
  getGossipState: () => request("/api/gossip"),
  getEvents: () => request("/api/events"),

  // Chaos Mode
  getChaosState: () => request("/api/chaos"),
  toggleChaos: (enabled: boolean) =>
    request("/api/chaos", {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),
};
