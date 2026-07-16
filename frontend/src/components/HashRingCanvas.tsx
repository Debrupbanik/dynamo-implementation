"use client";

import { useRef, useEffect, useCallback } from "react";

interface RingNode {
  id: string;
  angle: number;
  status: "alive" | "dead";
  tokenCount: number;
}

interface HashRingCanvasProps {
  nodes: RingNode[];
  highlightedKey?: string;
  highlightedNodes?: string[];
  onNodeClick?: (nodeId: string) => void;
}

const NODE_COLORS: Record<string, string> = {
  node_A: "#3b82f6",
  node_B: "#8b5cf6",
  node_C: "#22d3ee",
  node_D: "#10b981",
  node_E: "#f59e0b",
  node_F: "#ec4899",
  node_G: "#ef4444",
  node_H: "#6366f1",
};

function getNodeColor(nodeId: string): string {
  if (NODE_COLORS[nodeId]) return NODE_COLORS[nodeId];
  
  // Generate a stable, pleasant hex color from hashStr
  const hash = hashStr(nodeId);
  const r = (hash & 0xFF0000) >> 16;
  const g = (hash & 0x00FF00) >> 8;
  const b = hash & 0x0000FF;
  
  // Keep colors bright and visible on dark background
  const scale = 120;
  const rh = Math.min(255, (r % 120) + scale).toString(16).padStart(2, "0");
  const gh = Math.min(255, (g % 120) + scale).toString(16).padStart(2, "0");
  const bh = Math.min(255, (b % 120) + scale).toString(16).padStart(2, "0");
  
  return `#${rh}${gh}${bh}`;
}

function hashStr(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
  return Math.abs(h);
}

export default function HashRingCanvas({
  nodes,
  highlightedKey,
  highlightedNodes = [],
  onNodeClick,
}: HashRingCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animationRef = useRef<number>(0);
  const timeRef = useRef(0);
  const hoveredNodeRef = useRef<string | null>(null);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.scale(dpr, dpr);

    const w = rect.width;
    const h = rect.height;
    const cx = w / 2;
    const cy = h / 2;
    const radius = Math.min(cx, cy) - 60;

    timeRef.current += 0.005;
    const t = timeRef.current;

    // Clear
    ctx.clearRect(0, 0, w, h);

    // Draw ring background glow
    const ringGlow = ctx.createRadialGradient(cx, cy, radius - 30, cx, cy, radius + 30);
    ringGlow.addColorStop(0, "rgba(59, 130, 246, 0.02)");
    ringGlow.addColorStop(0.5, "rgba(59, 130, 246, 0.05)");
    ringGlow.addColorStop(1, "rgba(59, 130, 246, 0)");
    ctx.fillStyle = ringGlow;
    ctx.fillRect(0, 0, w, h);

    // Draw the ring
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(99, 115, 171, 0.25)";
    ctx.lineWidth = 2;
    ctx.stroke();

    // Draw animated ring highlight
    ctx.beginPath();
    ctx.arc(cx, cy, radius, t % (Math.PI * 2), (t % (Math.PI * 2)) + 0.5);
    ctx.strokeStyle = "rgba(59, 130, 246, 0.6)";
    ctx.lineWidth = 3;
    ctx.stroke();

    // Draw arcs between nodes (key ranges)
    if (nodes.length > 1) {
      const sortedNodes = [...nodes].sort((a, b) => a.angle - b.angle);
      for (let i = 0; i < sortedNodes.length; i++) {
        const node = sortedNodes[i];
        const nextNode = sortedNodes[(i + 1) % sortedNodes.length];
        const startAngle = node.angle - Math.PI / 2;
        const endAngle = nextNode.angle - Math.PI / 2;

        ctx.beginPath();
        ctx.arc(cx, cy, radius, startAngle, endAngle);
        const color = getNodeColor(node.id);
        ctx.strokeStyle = highlightedNodes.includes(node.id)
          ? color
          : color + "40";
        ctx.lineWidth = highlightedNodes.includes(node.id) ? 4 : 2;
        ctx.stroke();
      }
    }

    // Draw connection lines for highlighted nodes (replication arrows)
    if (highlightedNodes.length > 1) {
      ctx.setLineDash([5, 5]);
      for (let i = 0; i < highlightedNodes.length - 1; i++) {
        const n1 = nodes.find((n) => n.id === highlightedNodes[i]);
        const n2 = nodes.find((n) => n.id === highlightedNodes[i + 1]);
        if (n1 && n2) {
          const x1 = cx + Math.cos(n1.angle - Math.PI / 2) * (radius - 20);
          const y1 = cy + Math.sin(n1.angle - Math.PI / 2) * (radius - 20);
          const x2 = cx + Math.cos(n2.angle - Math.PI / 2) * (radius - 20);
          const y2 = cy + Math.sin(n2.angle - Math.PI / 2) * (radius - 20);

          ctx.beginPath();
          ctx.moveTo(x1, y1);
          ctx.lineTo(x2, y2);
          ctx.strokeStyle = "rgba(34, 211, 238, 0.5)";
          ctx.lineWidth = 1.5;
          ctx.stroke();
        }
      }
      ctx.setLineDash([]);
    }

    // Draw nodes on the ring
    for (const node of nodes) {
      const angle = node.angle - Math.PI / 2;
      const x = cx + Math.cos(angle) * radius;
      const y = cy + Math.sin(angle) * radius;

      const isHighlighted = highlightedNodes.includes(node.id);
      const isHovered = hoveredNodeRef.current === node.id;
      const baseSize = isHighlighted ? 14 : 10;
      const size = isHovered ? baseSize + 4 : baseSize;
      const color = getNodeColor(node.id);

      // Outer glow
      if (node.status === "alive") {
        const glow = ctx.createRadialGradient(x, y, 0, x, y, size * 2.5);
        glow.addColorStop(0, color + "40");
        glow.addColorStop(1, color + "00");
        ctx.fillStyle = glow;
        ctx.fillRect(x - size * 3, y - size * 3, size * 6, size * 6);
      }

      // Node circle
      ctx.beginPath();
      ctx.arc(x, y, size, 0, Math.PI * 2);

      if (node.status === "dead") {
        ctx.fillStyle = "#374151";
        ctx.strokeStyle = "#ef4444";
        ctx.lineWidth = 2;
        ctx.fill();
        ctx.stroke();

        // X mark for dead nodes
        ctx.beginPath();
        ctx.moveTo(x - 4, y - 4);
        ctx.lineTo(x + 4, y + 4);
        ctx.moveTo(x + 4, y - 4);
        ctx.lineTo(x - 4, y + 4);
        ctx.strokeStyle = "#ef4444";
        ctx.lineWidth = 2;
        ctx.stroke();
      } else {
        ctx.fillStyle = color;
        ctx.fill();

        if (isHighlighted) {
          ctx.strokeStyle = "#fff";
          ctx.lineWidth = 2;
          ctx.stroke();
        }
      }

      // Label
      const labelRadius = radius + 30;
      const lx = cx + Math.cos(angle) * labelRadius;
      const ly = cy + Math.sin(angle) * labelRadius;

      ctx.font = `${isHighlighted ? "700" : "600"} 12px Inter, sans-serif`;
      ctx.fillStyle = isHighlighted ? "#fff" : "#94a3b8";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(node.id.replace("node_", ""), lx, ly);
    }

    // Draw key position on ring
    if (highlightedKey) {
      const keyHash = hashStr(highlightedKey);
      const keyAngle = ((keyHash % 360) / 360) * Math.PI * 2 - Math.PI / 2;
      const kx = cx + Math.cos(keyAngle) * radius;
      const ky = cy + Math.sin(keyAngle) * radius;

      // Key marker (diamond)
      ctx.save();
      ctx.translate(kx, ky);
      ctx.rotate(Math.PI / 4);
      ctx.fillStyle = "#f59e0b";
      ctx.fillRect(-6, -6, 12, 12);
      ctx.restore();

      // Key label
      ctx.font = "500 11px 'JetBrains Mono', monospace";
      ctx.fillStyle = "#f59e0b";
      ctx.textAlign = "center";
      const klx = cx + Math.cos(keyAngle) * (radius - 35);
      const kly = cy + Math.sin(keyAngle) * (radius - 35);
      ctx.fillText(highlightedKey, klx, kly);
    }

    // Center text
    ctx.font = "700 16px Inter, sans-serif";
    ctx.fillStyle = "rgba(226, 232, 240, 0.9)";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("HASH RING", cx, cy - 12);

    ctx.font = "500 11px 'JetBrains Mono', monospace";
    ctx.fillStyle = "rgba(148, 163, 184, 0.8)";
    ctx.fillText(`${nodes.length} nodes`, cx, cy + 10);

    animationRef.current = requestAnimationFrame(draw);
  }, [nodes, highlightedKey, highlightedNodes]);

  useEffect(() => {
    animationRef.current = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(animationRef.current);
  }, [draw]);

  const handleClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!onNodeClick || !canvasRef.current) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const cx = rect.width / 2;
    const cy = rect.height / 2;
    const radius = Math.min(cx, cy) - 60;

    for (const node of nodes) {
      const angle = node.angle - Math.PI / 2;
      const x = cx + Math.cos(angle) * radius;
      const y = cy + Math.sin(angle) * radius;
      const dist = Math.sqrt((mx - x) ** 2 + (my - y) ** 2);
      if (dist < 18) {
        onNodeClick(node.id);
        return;
      }
    }
  };

  return (
    <canvas
      ref={canvasRef}
      onClick={handleClick}
      style={{
        width: "100%",
        height: "100%",
        minHeight: 380,
        cursor: "pointer",
      }}
    />
  );
}
