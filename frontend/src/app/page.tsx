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
import IntroTour, { TOUR_STEPS } from "@/components/IntroTour";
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

interface CourseStep {
  title: string;
  concept: string;
  goal: string;
  spotlight: "sidebar" | "ring" | "operations" | "clock" | "gossip" | "merkle" | "events";
  validate: (
    cluster: ClusterState | null,
    selectedKey: string,
    highlightedNodes: string[],
    versionData: any,
    gossipData: any,
    merkleData: any,
    lastResult: any,
    config: any
  ) => boolean;
}

const COURSE_STEPS: CourseStep[] = [
  {
    title: "1. Consistent Hashing",
    concept: "Greetings, Cadet! I am Vogels-BOT, your database architect guide. Let's scale Amazon's shopping cart using Dynamo! To divide the load across servers without hot spots or master nodes, we map keys and servers onto a circular 360-degree Consistent Hashing Ring. Let's recruit a new server Node!",
    goal: "Locate the flashing 'Add Node' field in the left sidebar, type a server name like 'node_F', and click '+ Add'. Observe how new virtual nodes are assigned slots on the Hash Ring, taking over key segments without reshuffling existing files.",
    spotlight: "ring",
    validate: (cluster) => !!cluster && Object.keys(cluster.nodes).length > 5,
  },
  {
    title: "2. The Replica Ring (Replication)",
    concept: "Outstanding! Node F is active. But a single server is a single point of failure. We must replicate! In Dynamo, every write coordinates with N successive physical nodes clockwise along the ring (the Preference List). Let's write some cart data!",
    goal: "Go to the flashing Operations Console on the right. An entry (key 'cart_1', value 'shopping_cart') is prefilled. Click PUT. Watch the circular ring highlight the coordinator and replication target nodes in violet.",
    spotlight: "ring",
    validate: (cluster, selectedKey, highlightedNodes) => !!cluster && selectedKey !== "" && highlightedNodes.length > 0,
  },
  {
    title: "3. Clocks of Branching (Vector Clocks)",
    concept: "A distributed system has no single clock. Under network splits, multiple clients can write to the same key simultaneously. To detect concurrent updates and version branches, Dynamo stamps data with Vector Clocks: [Node: Count] maps. Let's trigger a version update!",
    goal: "Modify the value of 'cart_1' in the console (e.g. add a mouse to the cart) and click PUT again. Now look down at the flashing 'Vector Clock Timeline' panel to see the causal version stack and clock branch.",
    spotlight: "clock",
    validate: (cluster, selectedKey, highlightedNodes, versionData) => {
      if (!versionData || !versionData.versions_by_node) return false;
      const total = Object.values(versionData.versions_by_node).reduce((acc: number, val: any) => acc + val.length, 0);
      return total > 1;
    },
  },
  {
    title: "4. The Tunable Quorum Codex",
    concept: "Under the CAP theorem, we trade strict consistency for write latency! Dynamo lets us tune this tradeoff via three variables: N (replicas), R (read quorum), and W (write quorum). If R + W > N, reads overlap writes, guaranteeing consistency. Let's tune for speed!",
    goal: "In the flashing config boxes in the top bar, set W = 1 and R = 1 with N = 3, then click Apply. This weak quorum ensures instant writes and reads by requiring only 1 acknowledgment.",
    spotlight: "operations",
    validate: (cluster, selectedKey, highlightedNodes, versionData, gossipData, merkleData, lastResult, config) => {
      return !!config && config.W === 1 && config.R === 1;
    },
  },
  {
    title: "5. Outage Chaos & Handoffs",
    concept: "Disaster strikes! A server crashed in production. But Amazon's cart must NEVER reject writes. Under a Sloppy Quorum, if primary nodes are down, we route replicas to alternative healthy nodes, saving a temporary 'hint'. Let's trigger a hinted handoff!",
    goal: "Click the flashing '⚡ Kill' button on any node. Perform a PUT write. Note the replica stored on a fallback peer with a hint tag. Finally, click '💚 Revive' on the killed node and watch the hints deliver back automatically!",
    spotlight: "sidebar",
    validate: (cluster, selectedKey, highlightedNodes, versionData, gossipData, merkleData, lastResult) => {
      return !!cluster && (
        Object.values(cluster.nodes).some((n: any) => n.total_requests > 0) &&
        (cluster.killed_count > 0 || (lastResult && lastResult.steps && lastResult.steps.some((s: any) => s.action === 'replicate' && s.success === true)))
      );
    },
  },
  {
    title: "6. Anti-Entropy (Merkle Trees)",
    concept: "If servers are offline for long periods, they drift out of sync. To catch up without scanning massive folders, peers generate Merkle Trees (hash trees). By comparing root hashes, they identify differing keys in O(log N) operations. Let's inspect anti-entropy sync!",
    goal: "Look at the flashing 'Merkle Tree Sync' panel at the bottom. Notice how peer trees are dynamically compared. They will reconcile and converge to show 'In Sync' status.",
    spotlight: "merkle",
    validate: (cluster, selectedKey, highlightedNodes, versionData, gossipData, merkleData) => {
      return !!merkleData && !!merkleData.comparisons && merkleData.comparisons.length > 0;
    },
  },
  {
    title: "7. The Gossip Protocol",
    concept: "Dynamo runs without a master coordinator! Nodes discover each other and track health status by contacting a random peer every second. This decentralized Gossip Protocol spreads membership info exponentially. Observe peer status logs!",
    goal: "Observe the flashing 'Gossip Protocol' directories panel. You have completed the Dynamo Architect Academy course! Explore the sandbox freely.",
    spotlight: "gossip",
    validate: (cluster, selectedKey, highlightedNodes, versionData, gossipData) => {
      return !!gossipData && !!gossipData.nodes && Object.keys(gossipData.nodes).length > 0;
    },
  },
];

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

  // Onboarding Intro Tour States
  const [isTourActive, setIsTourActive] = useState(false);
  const [tourStep, setTourStep] = useState(0);

  // Course Mode States
  const [isCourseMode, setIsCourseMode] = useState(false);
  const [currentStep, setCurrentStep] = useState(0);
  const [taskCompleted, setTaskCompleted] = useState(false);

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

  // Check if user has already seen the tour on this session
  useEffect(() => {
    const hasSeenTour = sessionStorage.getItem("dynamo_seen_tour");
    if (!hasSeenTour) {
      setIsTourActive(true);
    }
  }, []);

  // Task validation logic
  useEffect(() => {
    if (!isCourseMode) return;
    const step = COURSE_STEPS[currentStep];
    const completed = step.validate(
      cluster,
      selectedKey,
      highlightedNodes,
      versionData,
      gossipData,
      merkleData,
      lastResult,
      config
    );
    setTaskCompleted(completed);
  }, [isCourseMode, currentStep, cluster, selectedKey, highlightedNodes, versionData, gossipData, merkleData, lastResult, config]);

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

  // Intro Tour Actions
  const handleTourNext = () => {
    if (tourStep < TOUR_STEPS.length - 1) {
      setTourStep((prev) => prev + 1);
    } else {
      handleTourFinish();
    }
  };

  const handleTourBack = () => {
    if (tourStep > 0) {
      setTourStep((prev) => prev - 1);
    }
  };

  const handleTourFinish = () => {
    setIsTourActive(false);
    sessionStorage.setItem("dynamo_seen_tour", "true");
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

  // Determine active spotlight focus
  const activeSpotlight = isTourActive
    ? TOUR_STEPS[tourStep].spotlight
    : isCourseMode
    ? COURSE_STEPS[currentStep].spotlight
    : null;

  // XP Calculations
  const currentXp = currentStep * 100 + (taskCompleted ? 100 : 0);
  const totalXp = COURSE_STEPS.length * 100;
  const xpPercentage = (currentXp / totalXp) * 100;
  const currentLevel =
    currentXp >= 600
      ? "Distributed Master 🏆"
      : currentXp >= 300
      ? "Systems Architect ⚙️"
      : "Systems Cadet 🤖";

  // Dynamic visual target checks
  const isNodeKillTarget = isCourseMode && !taskCompleted && currentStep === 4 && !!cluster && cluster.killed_count === 0;
  const isNodeReviveTarget = isCourseMode && !taskCompleted && currentStep === 4 && !!cluster && cluster.killed_count > 0;
  const isOperationsPutTarget =
    (isCourseMode && !taskCompleted && (currentStep === 1 || currentStep === 2)) ||
    (isTourActive && tourStep === 3);
  const isAddNodeTarget =
    (isCourseMode && !taskCompleted && currentStep === 0) ||
    (isTourActive && tourStep === 2);
  const isHeaderConfigTarget =
    (isCourseMode && !taskCompleted && currentStep === 3) ||
    (isTourActive && tourStep === 5);
  const isVectorClockTarget =
    (isCourseMode && !taskCompleted && currentStep === 2) ||
    (isTourActive && tourStep === 4);
  const isGossipTarget =
    (isCourseMode && !taskCompleted && currentStep === 6) ||
    (isTourActive && tourStep === 4);
  const isMerkleTarget =
    (isCourseMode && !taskCompleted && currentStep === 5) ||
    (isTourActive && tourStep === 4);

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
      {/* Automatic Welcome Intro Tour Popup */}
      {isTourActive && (
        <IntroTour
          stepIndex={tourStep}
          onNext={handleTourNext}
          onBack={handleTourBack}
          onSkip={handleTourFinish}
        />
      )}

      {/* Header */}
      <header className={styles.header}>
        <div className={styles.headerLeft}>
          <div className={styles.logo}>
            <div className={styles.logoIcon}>◆</div>
            <h1 className={styles.title}>Dynamo</h1>
          </div>
          <span className={styles.subtitle}>Distributed Key-Value Store Visualizer</span>
        </div>

        {/* Mode Toggle Selector */}
        <div className={styles.modeToggle}>
          <button 
            className={`btn btn-sm ${!isCourseMode ? "btn-primary" : "btn-ghost"}`}
            onClick={() => setIsCourseMode(false)}
          >
            💻 Explore Sandbox
          </button>
          <button 
            className={`btn btn-sm ${isCourseMode ? "btn-primary" : "btn-ghost"} ${isTourActive && tourStep === 6 ? "game-target" : ""}`}
            onClick={() => {
              setIsCourseMode(true);
              setCurrentStep(0);
            }}
          >
            🎓 Interactive Course
          </button>
        </div>

        <div className={styles.headerRight}>
          <div className={`${styles.configGroup} ${isHeaderConfigTarget ? "game-target" : ""}`}>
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
        {/* Left Sidebar — Cluster Status & Guided Instructions */}
        <aside className={`glass-card ${styles.sidebar} ${activeSpotlight && activeSpotlight !== "sidebar" ? "dimmed" : ""}`}>
          {isCourseMode && (
            <div className={styles.courseGuide}>
              <div className={styles.courseHeader}>
                <span className={styles.courseStepIndicator}>CHAPTER {currentStep + 1} OF {COURSE_STEPS.length}</span>
                <span className={`badge ${taskCompleted ? "badge-green" : "badge-amber"}`}>
                  {taskCompleted ? "🎉 QUEST COMPLETE" : "⏳ ACTIVE QUEST"}
                </span>
              </div>
              <h3 className={styles.courseStepTitle}>{COURSE_STEPS[currentStep].title}</h3>
              
              {/* Vogels-BOT NPC speech box */}
              <div className={styles.botSpeechBox}>
                <div className={styles.botAvatar}>🤖</div>
                <div className={styles.botSpeechText}>
                  <strong>Vogels-BOT:</strong> {COURSE_STEPS[currentStep].concept}
                </div>
              </div>

              <div className={styles.courseTaskBox}>
                <strong>Quest Objective:</strong> {COURSE_STEPS[currentStep].goal}
              </div>
              
              <div className={styles.courseNav}>
                <button 
                  className="btn btn-ghost btn-sm"
                  disabled={currentStep === 0}
                  onClick={() => setCurrentStep(prev => prev - 1)}
                >
                  ◀ BACK
                </button>
                <button 
                  className={`btn btn-sm ${taskCompleted ? "btn-success" : "btn-ghost"}`}
                  disabled={currentStep === COURSE_STEPS.length - 1 && !taskCompleted}
                  onClick={() => {
                    if (currentStep < COURSE_STEPS.length - 1) {
                      setCurrentStep(prev => prev + 1);
                    }
                  }}
                  style={{
                    boxShadow: taskCompleted ? "0 0 15px var(--accent-green)" : "none",
                  }}
                >
                  {currentStep === COURSE_STEPS.length - 1 ? "VICTORY 🏆" : "NEXT QUEST ▶"}
                </button>
              </div>

              {/* Level / XP Progress HUD */}
              <div className={styles.xpPanel}>
                <div className={styles.xpHeader}>
                  <span className={styles.levelIndicator}>{currentLevel}</span>
                  <span>{currentXp} / {totalXp} XP</span>
                </div>
                <div className={styles.xpBarTrack}>
                  <div 
                    className={styles.xpBarFill} 
                    style={{ width: `${xpPercentage}%` }}
                  />
                </div>
              </div>
            </div>
          )}

          <div className="section-header">
            <h3 className="section-title"><span>Cluster Status</span></h3>
          </div>

          {cluster && (
            <ClusterStatus
              nodes={cluster.nodes}
              onKillNode={handleKillNode}
              onReviveNode={handleReviveNode}
              selectedNode={selectedNode}
              onSelectNode={setSelectedNode}
              isKillTarget={isNodeKillTarget}
              isReviveTarget={isNodeReviveTarget}
            />
          )}
          
          <div className={`${styles.addNodeSection} ${isAddNodeTarget ? "game-target" : ""}`}>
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
        <section className={`glass-card ${styles.ringSection} ${activeSpotlight && activeSpotlight !== "ring" ? "dimmed" : ""} ${isTourActive && tourStep === 1 ? "game-target" : ""}`}>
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
        <aside className={`glass-card ${styles.sidebar} ${activeSpotlight && activeSpotlight !== "operations" ? "dimmed" : ""}`}>
          <OperationsConsole
            onGet={handleGet}
            onPut={handlePut}
            lastResult={lastResult}
            allKeys={allKeys}
            isPutTarget={isOperationsPutTarget}
          />
        </aside>

        {/* Bottom Panels */}
        <div className={styles.bottomPanels}>
          <VectorClockPanel 
            versionData={versionData} 
            selectedKey={selectedKey} 
            className={`${activeSpotlight && activeSpotlight !== "clock" ? "dimmed" : ""} ${isVectorClockTarget ? "game-target" : ""}`}
          />
          <GossipPanel 
            gossipData={gossipData} 
            className={`${activeSpotlight && activeSpotlight !== "gossip" ? "dimmed" : ""} ${isGossipTarget ? "game-target" : ""}`}
          />
          <MerklePanel 
            merkleData={merkleData} 
            className={`${activeSpotlight && activeSpotlight !== "merkle" ? "dimmed" : ""} ${isMerkleTarget ? "game-target" : ""}`}
          />
          <EventLogPanel 
            events={cluster?.events || []} 
            className={activeSpotlight && activeSpotlight !== "events" ? "dimmed" : ""}
          />
        </div>
      </main>
    </div>
  );
}
