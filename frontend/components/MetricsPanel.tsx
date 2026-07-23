'use client';

import { useEffect, useMemo, useState } from 'react';
import { useSocket } from '@/lib/useSocket';
import { FLAG_WINDOW_MINUTES, TPS_WINDOW_SECONDS } from '@/lib/config';

function percentile(values: number[], p: number): number {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const idx = Math.min(
    sorted.length - 1,
    Math.ceil((p / 100) * sorted.length) - 1,
  );
  return sorted[Math.max(0, idx)];
}

function Stat({
  label,
  value,
  unit,
  accent,
}: {
  label: string;
  value: string;
  unit?: string;
  accent: string;
}) {
  return (
    <div className="rounded-lg border border-edge bg-panelalt px-4 py-3">
      <div className="text-xs uppercase tracking-wide text-gray-500">{label}</div>
      <div className="mt-1 flex items-baseline gap-1">
        <span className={`text-2xl font-semibold tabular-nums ${accent}`}>
          {value}
        </span>
        {unit && <span className="text-xs text-gray-500">{unit}</span>}
      </div>
    </div>
  );
}

export default function MetricsPanel() {
  const { decisions } = useSocket();
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);

  const { tps, p99, flaggedCount } = useMemo(() => {
    const tpsCutoff = now - TPS_WINDOW_SECONDS * 1000;
    const flagCutoff = now - FLAG_WINDOW_MINUTES * 60 * 1000;

    let recent = 0;
    let flagged = 0;
    const latencies: number[] = [];

    for (const d of decisions) {
      const ts = new Date(d.decided_at).getTime();
      const valid = !Number.isNaN(ts);
      if (valid && ts >= tpsCutoff) recent += 1;
      if (Number.isFinite(d.latency_ms)) latencies.push(d.latency_ms);
      if (
        (d.decision === 'REVIEW' || d.decision === 'DECLINE') &&
        (!valid || ts >= flagCutoff)
      ) {
        flagged += 1;
      }
    }

    return {
      tps: recent / TPS_WINDOW_SECONDS,
      p99: percentile(latencies, 99),
      flaggedCount: flagged,
    };
  }, [decisions, now]);

  return (
    <div className="grid grid-cols-3 gap-3">
      <Stat
        label={`TPS · ${TPS_WINDOW_SECONDS}s`}
        value={tps.toFixed(1)}
        unit="dec/s"
        accent="text-sky-300"
      />
      <Stat
        label="P99 latency"
        value={p99.toFixed(0)}
        unit="ms"
        accent="text-violet-300"
      />
      <Stat
        label={`Flagged · ${FLAG_WINDOW_MINUTES}m`}
        value={String(flaggedCount)}
        accent="text-rose-300"
      />
    </div>
  );
}
