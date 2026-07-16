"use client";

import React from "react";
import styles from "./IntroTour.module.css";

export interface TourStep {
  title: string;
  description: string;
  position: "center" | "right-of-left-sidebar" | "left-of-right-sidebar" | "above-bottom" | "below-header-right" | "below-header-center";
  spotlight: "sidebar" | "ring" | "operations" | "clock" | "gossip" | "merkle" | "events" | null;
}

export const TOUR_STEPS: TourStep[] = [
  {
    title: "Welcome to Dynamo! 🚀",
    description: "This is a working simulator of Amazon's Dynamo distributed key-value store. Let's take a quick 45-second tour to see how to control the cluster and verify replication!",
    position: "center",
    spotlight: null,
  },
  {
    title: "1. The Consistent Hash Ring",
    description: "This is the core mapping ring. Keys (like shopping carts) and server nodes are hashed into a 360-degree circular space. Operations walk clockwise to find their coordinator and replica peers.",
    position: "center",
    spotlight: "ring",
  },
  {
    title: "2. Cluster Status & Management",
    description: "Here you can monitor the active servers. You can click 'Kill' to simulate node failures, or 'Revive' to trigger recovery. You can also recruit new servers dynamically!",
    position: "right-of-left-sidebar",
    spotlight: "sidebar",
  },
  {
    title: "3. Client Operations Console",
    description: "Execute GET (read) and PUT (write) operations here. Every write will coordinate replication across the cluster preference list, showing latency and quorum status in real-time.",
    position: "left-of-right-sidebar",
    spotlight: "operations",
  },
  {
    title: "4. Bottom Visualizers",
    description: "These panels track advanced internals: Vector Clocks (causal version branches), Gossip Protocol (decentralized peer discovery), and Merkle Trees (anti-entropy sync status).",
    position: "above-bottom",
    spotlight: "clock",
  },
  {
    title: "5. Tunable Quorum & Chaos",
    description: "Configure consistency settings (N, R, W) or activate Chaos Mode to test Dynamo under randomized node crash cycles. Watch availability and consistency trade-offs live!",
    position: "below-header-right",
    spotlight: null,
  },
  {
    title: "6. Interactive Course Mode 🎮",
    description: "Ready to test your systems architect skills? Switch to 'Interactive Course' at the top to complete hands-on coding quests guided by Vogels-BOT and level up your XP!",
    position: "below-header-center",
    spotlight: null,
  },
];

interface IntroTourProps {
  stepIndex: number;
  onNext: () => void;
  onBack: () => void;
  onSkip: () => void;
}

const POSITION_STYLES: Record<string, React.CSSProperties> = {
  center: {
    top: "50%",
    left: "50%",
    transform: "translate(-50%, -50%)",
    position: "fixed",
  },
  "right-of-left-sidebar": {
    top: "160px",
    left: "310px",
    position: "absolute",
  },
  "left-of-right-sidebar": {
    top: "160px",
    right: "350px",
    position: "absolute",
  },
  "above-bottom": {
    bottom: "340px",
    left: "50%",
    transform: "translateX(-50%)",
    position: "absolute",
  },
  "below-header-right": {
    top: "80px",
    right: "30px",
    position: "absolute",
  },
  "below-header-center": {
    top: "80px",
    left: "50%",
    transform: "translateX(-50%)",
    position: "absolute",
  },
};

export default function IntroTour({
  stepIndex,
  onNext,
  onBack,
  onSkip,
}: IntroTourProps) {
  const step = TOUR_STEPS[stepIndex];
  const isFinalStep = stepIndex === TOUR_STEPS.length - 1;

  return (
    <div className={styles.tourOverlay}>
      <div 
        className={`glass-card ${styles.tourCard} ${styles[step.position]}`}
        style={POSITION_STYLES[step.position]}
      >
        {/* Pointer Arrow depending on position */}
        {step.position !== "center" && (
          <div className={`${styles.arrow} ${styles[`arrow-${step.position}`]}`} />
        )}

        <div className={styles.header}>
          <h4 className={styles.stepTitle}>{step.title}</h4>
          <span className={styles.stepBadge}>
            {stepIndex + 1} / {TOUR_STEPS.length}
          </span>
        </div>
        
        <p className={styles.stepDescription}>{step.description}</p>
        
        <div className={styles.footer}>
          <button className="btn btn-ghost btn-sm" onClick={onSkip}>
            Skip Tour
          </button>
          
          <div className={styles.navGroup}>
            <button 
              className="btn btn-ghost btn-sm"
              onClick={onBack}
              disabled={stepIndex === 0}
            >
              ◀ Back
            </button>
            <button 
              className="btn btn-primary btn-sm"
              onClick={onNext}
              style={{
                boxShadow: isFinalStep ? "0 0 15px var(--accent-purple)" : "none",
              }}
            >
              {isFinalStep ? "Finish 🏁" : "Next ▶"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
