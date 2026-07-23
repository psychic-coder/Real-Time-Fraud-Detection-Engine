'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import dynamic from 'next/dynamic';
import { ORCHESTRATOR_HTTP_URL, RINGS_POLL_MS } from '@/lib/config';
import type { RingEvent } from '@/lib/types';

const ForceGraph2D = dynamic(() => import('react-force-graph-2d'), {
  ssr: false,
  loading: () => (
    <div className="flex h-full items-center justify-center text-sm text-gray-600">
      Loading graph…
    </div>
  ),
});

interface GraphNode {
  id: string;
  ring: number;
  color: string;
}
interface GraphLink {
  source: string;
  target: string;
  color: string;
}

const PALETTE = [
  '#38bdf8', '#f472b6', '#a78bfa', '#34d399', '#fbbf24',
  '#fb7185', '#22d3ee', '#c084fc', '#4ade80', '#f97316',
];

function parseRings(payload: unknown): RingEvent[] {
  const arr = Array.isArray(payload)
    ? payload
    : Array.isArray((payload as { rings?: unknown })?.rings)
      ? (payload as { rings: unknown[] }).rings
      : [];
  const out: RingEvent[] = [];
  for (const raw of arr) {
    if (!raw || typeof raw !== 'object') continue;
    const r = raw as Record<string, unknown>;
    const ids = Array.isArray(r.account_ids)
      ? (r.account_ids as unknown[]).map(String)
      : [];
    if (ids.length === 0) continue;
    out.push({
      ring_id: Number(r.ring_id ?? 0),
      account_ids: ids,
      size: Number(r.size ?? ids.length),
      density: Number(r.density ?? 0),
      correlation_id: typeof r.correlation_id === 'string' ? r.correlation_id : undefined,
      timestamp: typeof r.timestamp === 'string' ? r.timestamp : undefined,
    });
  }
  return out;
}

export default function RingGraph() {
  const [rings, setRings] = useState<RingEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [dims, setDims] = useState({ width: 0, height: 0 });

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const res = await fetch(`${ORCHESTRATOR_HTTP_URL}/rings`, {
          cache: 'no-store',
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (!alive) return;
        setRings(parseRings(data));
        setError(null);
      } catch (e) {
        if (!alive) return;
        setError(e instanceof Error ? e.message : 'fetch failed');
      }
    };
    load();
    const t = setInterval(load, RINGS_POLL_MS);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const box = entries[0].contentRect;
      setDims({ width: box.width, height: box.height });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const graph = useMemo(() => {
    const nodes = new Map<string, GraphNode>();
    const links: GraphLink[] = [];
    rings.forEach((ring, i) => {
      const color = PALETTE[i % PALETTE.length];
      ring.account_ids.forEach((id) => {
        if (!nodes.has(id)) nodes.set(id, { id, ring: ring.ring_id, color });
      });
      // Edges within a ring (chain keeps the mesh readable for large rings).
      for (let j = 0; j < ring.account_ids.length - 1; j += 1) {
        links.push({
          source: ring.account_ids[j],
          target: ring.account_ids[j + 1],
          color: `${color}66`,
        });
      }
      if (ring.account_ids.length > 2) {
        links.push({
          source: ring.account_ids[ring.account_ids.length - 1],
          target: ring.account_ids[0],
          color: `${color}66`,
        });
      }
    });
    return { nodes: Array.from(nodes.values()), links };
  }, [rings]);

  return (
    <div className="flex h-full flex-col rounded-lg border border-edge bg-panel">
      <div className="flex items-center justify-between border-b border-edge px-4 py-3">
        <h2 className="text-sm font-semibold text-gray-200">Fraud Ring Graph</h2>
        <span className="text-xs text-gray-500">
          {error ? (
            <span className="text-rose-400">rings unavailable</span>
          ) : (
            `${rings.length} rings · ${graph.nodes.length} accounts`
          )}
        </span>
      </div>
      <div ref={wrapRef} className="min-h-0 flex-1 overflow-hidden">
        {graph.nodes.length === 0 ? (
          <div className="flex h-full items-center justify-center text-sm text-gray-600">
            {error ? 'Could not load rings.' : 'No fraud rings detected.'}
          </div>
        ) : (
          <ForceGraph2D
            graphData={graph}
            width={dims.width || undefined}
            height={dims.height || undefined}
            backgroundColor="rgba(0,0,0,0)"
            nodeRelSize={5}
            nodeColor={(n: object) => (n as GraphNode).color}
            linkColor={(l: object) => (l as GraphLink).color}
            linkWidth={1.2}
            nodeLabel={(n: object) => {
              const gn = n as GraphNode;
              return `${gn.id} (ring ${gn.ring})`;
            }}
            cooldownTicks={80}
          />
        )}
      </div>
    </div>
  );
}
