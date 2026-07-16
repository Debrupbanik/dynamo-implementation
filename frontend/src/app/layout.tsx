import type { Metadata } from "next";
import "./globals.css";
import ShaderGradientBackground from "@/components/ShaderGradientBackground";

export const metadata: Metadata = {
  title: "Dynamo — Distributed Key-Value Store Visualizer",
  description:
    "Interactive visualization of Amazon's Dynamo distributed key-value store. Explore consistent hashing, vector clocks, sloppy quorum, hinted handoff, Merkle trees, and gossip protocols in real-time.",
  keywords: [
    "Dynamo",
    "distributed systems",
    "key-value store",
    "consistent hashing",
    "vector clocks",
    "CAP theorem",
  ],
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <ShaderGradientBackground />
        {children}
      </body>
    </html>
  );
}
