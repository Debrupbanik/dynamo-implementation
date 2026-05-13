"use client";

import { useState, useEffect, useCallback } from "react";
import { api } from "@/lib/api";
import HashRingCanvas from "@/components/HashRingCanvas";
import ClusterStatus from "@/components/ClusterStatus";
import OperationsConsole from "@/components/OperationsConsole";
import {
  VectorClockPanel,
  GossipPanel,
  MerklePanel,
  EventLogPanel,
} from "@/components/InfoPanels";
import styles from "./page.module.css";

interface ClusterState {
  config: { N: number; R: number; W: number };
  node_count: number;
  alive_count: number;
  killed_count: number;
  nodes: Record<string, NodeInfo>;
  ring: {
    nodes: Record<string, { tokens: number[]; token_count: number; status: string }>;
    killed_nodes: string[];
  };
  events: Array<{ type: string; data: Record<string, unknown>; timestamp: number }>;
}

interface NodeInfo {
  node_id: string;
  is_alive: boolean;
  total_requests: number;
  read_count: number;
  write_count: number;
  storage: { total_keys: number; total_versions: number; conflicted_keys: number };
  latency: { avg_read_ms: number; avg_write_ms: number; p99_read_ms: number; p99_write_ms: number };
}

export default function Dashboard() {
  const [cluster, setCluster] = useState<ClusterState | null>(null);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [selectedKey, setSelectedKey] = useState("");
  const [lastResult, setLastResult] = useState<Record<string, unknown> | null>(null);
  const [allKeys, setAllKeys] = useState<string[]>([]);
  const [versionData, setVersionData] = useState<Record<string, unknown> | null>(null);
  const [gossipData, setGossipData] = useState<{ nodes?: Record<string, { members?: Record<string, { status: string }> }> } | null>(null);
  const [merkleData, setMerkleData] = useState<{ comparisons?: Array<{ node_a: string; node_b: string; in_sync: boolean }> } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [highlightedNodes, setHighlightedNodes] = useState<string[]>([]);
  const [newNodeName, setNewNodeName] = useState("");
  const [config, setConfig] = useState({ N: 3, R: 2, W: 2 });
  const [chaosEnabled, setChaosEnabled] = useState(false);

  const fetchCluster = useCallback(async () => {
    try {
      const [data, chaos] = await Promise.all([
        api.getClusterState(),
        api.getChaosState(),
      ]);
      if (data.error) throw new Error(data.error);
      setCluster(data);
      setConfig(data.config);
      setChaosEnabled(chaos.enabled);
      setError(null);
    } catch {
      setError("Backend not running. Start with: python3 backend/server.py");
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchKeys = useCallback(async () => {
    try {
      const data = await api.getAllKeys();
      setAllKeys(data.keys || []);
    } catch { /* ignore */ }
  }, []);

  const fetchVisualizations = useCallback(async () => {
    try {
      const [gossip, merkle] = await Promise.all([
        api.getGossipState(),
        api.getMerkleState(),
      ]);
      setGossipData(gossip);
      setMerkleData(merkle);
    } catch { /* ignore */ }
  }, []);

  useEffect(() => {
    fetchCluster();
    fetchKeys();
    fetchVisualizations();
    const interval = setInterval(() => {
      fetchCluster();
      fetchKeys();
      fetchVisualizations();
    }, 3000);
    return () => clearInterval(interval);
  }, [fetchCluster, fetchKeys, fetchVisualizations]);

  const handleGet = async (key: string) => {
    setSelectedKey(key);
    const result = await api.getKey(key);
    setLastResult(result);
    if (result.preference_list) setHighlightedNodes(result.preference_list);
    const versions = await api.getVersionHistory(key);
    setVersionData(versions);
    fetchCluster();
  };

  const handlePut = async (key: string, value: string) => {
    setSelectedKey(key);
    const context = lastResult && (lastResult as { context?: unknown }).context
      ? (lastResult as { context?: unknown }).context
      : undefined;
    const result = await api.putKey(key, value, context);
    setLastResult(result);
    if (result.preference_list) setHighlightedNodes(result.preference_list);
    const versions = await api.getVersionHistory(key);
    setVersionData(versions);
    fetchCluster();
    fetchKeys();
    fetchVisualizations();
  };

  const handleKillNode = async (nodeId: string) => {
    await api.killNode(nodeId);
    fetchCluster();
    fetchVisualizations();
  };

  const handleReviveNode = async (nodeId: string) => {
    const result = await api.reviveNode(nodeId);
    setLastResult(result);
    fetchCluster();
    fetchVisualizations();
  };

  const handleAddNode = async () => {
    const name = newNodeName.trim() || `node_${String.fromCharCode(65 + (cluster?.node_count || 0))}`;
    await api.addNode(name);
    setNewNodeName("");
    fetchCluster();
    fetchVisualizations();
  };

  const handleRemoveNode = async (nodeId: string) => {
    await api.removeNode(nodeId);
    fetchCluster();
    fetchVisualizations();
  };

  const handleUpdateConfig = async () => {
    await api.updateConfig(config);
    fetchCluster();
  };

  // Build ring nodes for visualization
  const ringNodes = cluster
    ? Object.entries(cluster.ring.nodes).map(([id, info], idx, arr) => ({
        id,
        angle: (idx / arr.length) * Math.PI * 2,
        status: (info.status as "alive" | "dead") || "alive",
        tokenCount: info.token_count,
      }))
    : [];

  if (loading) {
    return (
      <div className={styles.loadingScreen}>
        <div className={styles.spinner} />
        <h2>Connecting to Dynamo Cluster...</h2>
        <p>Make sure the backend is running on port 8001</p>
      </div>
    );
  }

  return (
    <div className={styles.wrapper}>
      {/* Header */}
      <header className={styles.header}>
        <div className={styles.headerLeft}>
          <div className={styles.logo}>
            <div className={styles.logoIcon}>◆</div>
            <h1 className={styles.title}>Dynamo</h1>
          </div>
          <span className={styles.subtitle}>Distributed Key-Value Store Visualizer</span>
        </div>
        <div className={styles.headerRight}>
          <div className={styles.configGroup}>
            <label>N</label>
            <input type="number" className="input" value={config.N} min={1} max={10}
              onChange={(e) => setConfig({ ...config, N: parseInt(e.target.value) || 3 })}
              style={{ width: 50, padding: '6px 8px', textAlign: 'center' }} />
            <label>R</label>
            <input type="number" className="input" value={config.R} min={1} max={10}
              onChange={(e) => setConfig({ ...config, R: parseInt(e.target.value) || 2 })}
              style={{ width: 50, padding: '6px 8px', textAlign: 'center' }} />
            <label>W</label>
            <input type="number" className="input" value={config.W} min={1} max={10}
              onChange={(e) => setConfig({ ...config, W: parseInt(e.target.value) || 2 })}
              style={{ width: 50, padding: '6px 8px', textAlign: 'center' }} />
            <button className="btn btn-ghost btn-sm" onClick={handleUpdateConfig}>Apply</button>
          </div>
          <button 
            className={`btn btn-sm ${chaosEnabled ? 'btn-danger' : 'btn-ghost'}`}
            onClick={async () => {
              const res = await api.toggleChaos(!chaosEnabled);
              setChaosEnabled(res.enabled);
              fetchCluster();
            }}
          >
            {chaosEnabled ? "☢️ Chaos Active" : "🛡️ Start Chaos"}
          </button>
          {error && <span className="badge badge-red">{error}</span>}
          {cluster && (
            <div className={styles.clusterBadges}>
              <span className="badge badge-green">{cluster.alive_count} alive</span>
              {cluster.killed_count > 0 && (
                <span className="badge badge-red">{cluster.killed_count} down</span>
              )}
            </div>
          )}
        </div>
      </header>

      {/* Main Grid */}
      <main className={styles.mainGrid}>
        {/* Left Sidebar — Cluster Status */}
        <aside className={`glass-card ${styles.sidebar}`}>
          {cluster && (
            <ClusterStatus
              nodes={cluster.nodes}
              onKillNode={handleKillNode}
              onReviveNode={handleReviveNode}
              selectedNode={selectedNode}
              onSelectNode={setSelectedNode}
            />
          )}
          <div className={styles.addNodeSection}>
            <input
              className="input"
              placeholder="node_F"
              value={newNodeName}
              onChange={(e) => setNewNodeName(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleAddNode()}
            />
            <button className="btn btn-primary btn-sm" onClick={handleAddNode}>+ Add</button>
          </div>
          {selectedNode && (
            <button
              className="btn btn-danger btn-sm"
              style={{ width: '100%', marginTop: 8 }}
              onClick={() => { handleRemoveNode(selectedNode); setSelectedNode(null); }}
            >
              🗑️ Remove {selectedNode}
            </button>
          )}
        </aside>

        {/* Center — Hash Ring */}
        <section className={`glass-card ${styles.ringSection}`}>
          <HashRingCanvas
            nodes={ringNodes}
            highlightedKey={selectedKey}
            highlightedNodes={highlightedNodes}
            onNodeClick={(id) => {
              setSelectedNode(id);
              setHighlightedNodes([id]);
            }}
          />
        </section>

        {/* Right Sidebar — Operations */}
        <aside className={`glass-card ${styles.sidebar}`}>
          <OperationsConsole
            onGet={handleGet}
            onPut={handlePut}
            lastResult={lastResult}
            allKeys={allKeys}
          />
        </aside>

        {/* Bottom Panels */}
        <div className={styles.bottomPanels}>
          <VectorClockPanel versionData={versionData} selectedKey={selectedKey} />
          <GossipPanel gossipData={gossipData} />
          <MerklePanel merkleData={merkleData} />
          <EventLogPanel events={cluster?.events || []} />
        </div>
      </main>
    </div>
  );
}
