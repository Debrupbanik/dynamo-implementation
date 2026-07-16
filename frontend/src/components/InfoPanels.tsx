"use client";

import styles from "./InfoPanels.module.css";

interface VectorClockPanelProps {
  versionData: Record<string, unknown> | null;
  selectedKey: string;
  className?: string;
}

export function VectorClockPanel({ versionData, selectedKey, className }: VectorClockPanelProps) {
  const data = versionData as { versions_by_node?: Record<string, Array<{clock: Record<string, {counter: number}>; value: string; timestamp: number}>>; total_versions?: number } | null;
  return (
    <div className={`glass-card ${styles.panel} ${className || ""}`}>
      <div className="section-header">
        <h3 className="section-title"><span>Vector Clock Timeline</span></h3>
        {selectedKey && <span className="badge badge-purple">{selectedKey}</span>}
      </div>
      <div className={styles.content}>
        {!data || !data.versions_by_node || Object.keys(data.versions_by_node).length === 0 ? (
          <div className={styles.emptyState}>
            <div className={styles.emptyIcon}>🕰️</div>
            <p>Perform a PUT operation to see version history</p>
          </div>
        ) : (
          <div className={styles.versionTimeline}>
            {Object.entries(data.versions_by_node).map(([nodeId, versions]) => (
              <div key={nodeId} className={styles.nodeVersions}>
                <div className={styles.nodeLabel}>
                  <span className="status-dot alive" />
                  <span>{nodeId}</span>
                </div>
                {(versions as Array<{clock: Record<string, {counter: number}>; value: string}>).map((v, i) => (
                  <div key={i} className={styles.versionEntry}>
                    <div className={styles.versionDot} />
                    <div className={styles.versionInfo}>
                      <code className={styles.clockDisplay}>
                        [{Object.entries(v.clock).map(([n, c]) => `(${n.replace('node_', '')}, ${(c as {counter: number}).counter})`).join(', ')}]
                      </code>
                      <span className={styles.versionValue}>
                        {typeof v.value === 'string' ? v.value.substring(0, 40) : '...'} 
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            ))}
            <div className={styles.totalVersions}>
              Total: {data.total_versions} version(s)
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

interface GossipPanelProps {
  gossipData: { nodes?: Record<string, { members?: Record<string, { status: string }> }> } | null;
  className?: string;
}

export function GossipPanel({ gossipData, className }: GossipPanelProps) {
  return (
    <div className={`glass-card ${styles.panel} ${className || ""}`}>
      <div className="section-header">
        <h3 className="section-title"><span>Gossip Protocol</span></h3>
      </div>
      <div className={styles.content}>
        {!gossipData || !gossipData.nodes ? (
          <div className={styles.emptyState}>
            <div className={styles.emptyIcon}>🕸️</div>
            <p>Start the cluster to see gossip state</p>
          </div>
        ) : (
          <div className={styles.gossipGrid}>
            {Object.entries(gossipData.nodes).map(([nodeId, state]) => (
              <div key={nodeId} className={styles.gossipNode}>
                <div className={styles.gossipNodeHeader}>
                  <span className="status-dot alive" />
                  <span className={styles.gossipNodeId}>{nodeId}</span>
                </div>
                <div className={styles.gossipMembers}>
                  {state.members && Object.entries(state.members).map(([memberId, info]) => (
                    <span
                      key={memberId}
                      className={`${styles.memberDot} ${
                        (info as { status: string }).status === 'alive' ? styles.memberAlive : styles.memberDead
                      }`}
                      title={`${memberId}: ${(info as { status: string }).status}`}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

interface MerklePanelProps {
  merkleData: { comparisons?: Array<{ node_a: string; node_b: string; in_sync: boolean; root_hash_a?: string; root_hash_b?: string }> } | null;
  className?: string;
}

export function MerklePanel({ merkleData, className }: MerklePanelProps) {
  return (
    <div className={`glass-card ${styles.panel} ${className || ""}`}>
      <div className="section-header">
        <h3 className="section-title"><span>Merkle Tree Sync</span></h3>
      </div>
      <div className={styles.content}>
        {!merkleData || !merkleData.comparisons || merkleData.comparisons.length === 0 ? (
          <div className={styles.emptyState}>
            <div className={styles.emptyIcon}>🌳</div>
            <p>Store data to see replica sync status</p>
          </div>
        ) : (
          <div className={styles.merkleComparisons}>
            {merkleData.comparisons.map((comp, i) => (
              <div key={i} className={`${styles.compRow} ${comp.in_sync ? styles.inSync : styles.outOfSync}`}>
                <div className={styles.compNodes}>
                  <span>{comp.node_a.replace('node_', '')}</span>
                  <span className={styles.compArrow}>{comp.in_sync ? '✓' : '✗'}</span>
                  <span>{comp.node_b.replace('node_', '')}</span>
                </div>
                <span className={`badge ${comp.in_sync ? 'badge-green' : 'badge-red'}`}>
                  {comp.in_sync ? 'In Sync' : 'Divergent'}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

interface EventLogPanelProps {
  events: Array<{ type: string; data: Record<string, unknown>; timestamp: number }>;
  className?: string;
}

export function EventLogPanel({ events, className }: EventLogPanelProps) {
  return (
    <div className={`glass-card ${styles.panel} ${className || ""}`}>
      <div className="section-header">
        <h3 className="section-title"><span>Event Log</span></h3>
        <span className="badge badge-blue">{events.length}</span>
      </div>
      <div className={`${styles.content} ${styles.eventScroll}`}>
        {events.length === 0 ? (
          <div className={styles.emptyState}>
            <div className={styles.emptyIcon}>📋</div>
            <p>Interact with the cluster to see events</p>
          </div>
        ) : (
          [...events].reverse().map((event, i) => (
            <div key={i} className={styles.eventRow}>
              <span className={`${styles.eventType} badge ${
                event.type === 'put' ? 'badge-green' :
                event.type === 'node_killed' ? 'badge-red' :
                event.type === 'node_revived' ? 'badge-green' :
                event.type === 'hints_delivered' ? 'badge-amber' :
                'badge-blue'
              }`}>
                {event.type}
              </span>
              <span className={styles.eventDetail}>
                {JSON.stringify(event.data).substring(0, 60)}
              </span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
