"use client";

import styles from "./ClusterStatus.module.css";

interface NodeInfo {
  node_id: string;
  is_alive: boolean;
  total_requests: number;
  read_count: number;
  write_count: number;
  storage: {
    total_keys: number;
    total_versions: number;
    conflicted_keys: number;
  };
  latency: {
    avg_read_ms: number;
    avg_write_ms: number;
    p99_read_ms: number;
    p99_write_ms: number;
  };
}

interface ClusterStatusProps {
  nodes: Record<string, NodeInfo>;
  onKillNode: (nodeId: string) => void;
  onReviveNode: (nodeId: string) => void;
  selectedNode: string | null;
  onSelectNode: (nodeId: string) => void;
  isKillTarget?: boolean;
  isReviveTarget?: boolean;
}

export default function ClusterStatus({
  nodes,
  onKillNode,
  onReviveNode,
  selectedNode,
  onSelectNode,
  isKillTarget = false,
  isReviveTarget = false,
}: ClusterStatusProps) {
  const nodeList = Object.values(nodes);
  const aliveCount = nodeList.filter((n) => n.is_alive).length;

  return (
    <div className={styles.container}>
      <div className="section-header">
        <h2 className="section-title">
          <span>Cluster Status</span>
        </h2>
        <span className="badge badge-blue">
          {aliveCount}/{nodeList.length}
        </span>
      </div>

      <div className={styles.nodeList}>
        {nodeList.map((node) => (
          <div
            key={node.node_id}
            className={`${styles.nodeCard} ${
              selectedNode === node.node_id ? styles.selected : ""
            } ${!node.is_alive ? styles.dead : ""}`}
            onClick={() => onSelectNode(node.node_id)}
          >
            <div className={styles.nodeHeader}>
              <div className={styles.nodeIdentity}>
                <span
                  className={`status-dot ${
                    node.is_alive ? "alive" : "dead"
                  }`}
                />
                <span className={styles.nodeId}>{node.node_id}</span>
              </div>
              <button
                className={`btn btn-sm ${
                  node.is_alive ? "btn-danger" : "btn-success"
                } ${
                  (node.is_alive && isKillTarget) || (!node.is_alive && isReviveTarget) ? "game-target" : ""
                }`}
                onClick={(e) => {
                  e.stopPropagation();
                  node.is_alive
                    ? onKillNode(node.node_id)
                    : onReviveNode(node.node_id);
                }}
              >
                {node.is_alive ? "⚡ Kill" : "💚 Revive"}
              </button>
            </div>

            <div className={styles.statsGrid}>
              <div className={styles.stat}>
                <span className={styles.statLabel}>Keys</span>
                <span className={styles.statValue}>
                  {node.storage.total_keys}
                </span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statLabel}>Reads</span>
                <span className={styles.statValue}>{node.read_count}</span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statLabel}>Writes</span>
                <span className={styles.statValue}>{node.write_count}</span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statLabel}>Conflicts</span>
                <span
                  className={styles.statValue}
                  style={{
                    color:
                      node.storage.conflicted_keys > 0 ? "#f59e0b" : undefined,
                  }}
                >
                  {node.storage.conflicted_keys}
                </span>
              </div>
            </div>

            {node.is_alive && (
              <div className={styles.latencyBar}>
                <div className={styles.latencyItem}>
                  <span>R</span>
                  <div className={styles.barTrack}>
                    <div
                      className={styles.barFill}
                      style={{
                        width: `${Math.min(
                          (node.latency.avg_read_ms / 5) * 100,
                          100
                        )}%`,
                        background: "var(--accent-cyan)",
                      }}
                    />
                  </div>
                  <span className={styles.latMs}>
                    {node.latency.avg_read_ms}ms
                  </span>
                </div>
                <div className={styles.latencyItem}>
                  <span>W</span>
                  <div className={styles.barTrack}>
                    <div
                      className={styles.barFill}
                      style={{
                        width: `${Math.min(
                          (node.latency.avg_write_ms / 5) * 100,
                          100
                        )}%`,
                        background: "var(--accent-purple)",
                      }}
                    />
                  </div>
                  <span className={styles.latMs}>
                    {node.latency.avg_write_ms}ms
                  </span>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
