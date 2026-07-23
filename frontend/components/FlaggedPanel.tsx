'use client';

import { useEffect, useMemo, useState } from 'react';
import { useSocket } from '@/lib/useSocket';
import { FLAG_WINDOW_MINUTES } from '@/lib/config';

function fmtTime(iso: string) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleTimeString();
}

export default function FlaggedPanel() {
  const { decisions } = useSocket();
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(t);
  }, []);

  const flagged = useMemo(() => {
    const cutoff = now - FLAG_WINDOW_MINUTES * 60 * 1000;
    return decisions.filter((d) => {
      if (d.decision !== 'REVIEW' && d.decision !== 'DECLINE') return false;
      const ts = new Date(d.decided_at).getTime();
      return Number.isNaN(ts) ? true : ts >= cutoff;
    });
  }, [decisions, now]);

  return (
    <div className="flex h-full flex-col rounded-lg border border-edge bg-panel">
      <div className="flex items-center justify-between border-b border-edge px-4 py-3">
        <h2 className="text-sm font-semibold text-gray-200">
          Flagged · last {FLAG_WINDOW_MINUTES}m
        </h2>
        <span className="rounded bg-rose-500/15 px-2 py-0.5 text-xs font-semibold text-rose-300">
          {flagged.length}
        </span>
      </div>
      <div className="min-h-0 flex-1 space-y-2 overflow-auto p-3">
        {flagged.length === 0 && (
          <p className="py-8 text-center text-sm text-gray-600">
            No flagged decisions.
          </p>
        )}
        {flagged.map((d) => (
          <div
            key={d.transaction_id}
            className={`rounded-md border px-3 py-2 ${
              d.decision === 'DECLINE'
                ? 'border-rose-500/30 bg-rose-500/[0.06]'
                : 'border-amber-500/30 bg-amber-500/[0.06]'
            }`}
          >
            <div className="flex items-center justify-between">
              <span
                className={`text-xs font-bold ${
                  d.decision === 'DECLINE' ? 'text-rose-300' : 'text-amber-300'
                }`}
              >
                {d.decision}
              </span>
              <span className="text-[11px] text-gray-500">
                {fmtTime(d.decided_at)}
              </span>
            </div>
            <div className="mt-1 flex items-center gap-2 text-xs text-gray-400">
              <span className="font-mono">{d.account_id}</span>
              <span>·</span>
              <span className="tabular-nums">
                {d.amount.toLocaleString(undefined, { maximumFractionDigits: 2 })}
              </span>
              <span>·</span>
              <span className="tabular-nums">score {d.fraud_score.toFixed(2)}</span>
              {d.degraded && (
                <span className="rounded bg-orange-500/15 px-1 text-[10px] uppercase text-orange-300">
                  degraded
                </span>
              )}
            </div>
            {d.reasons.length > 0 && (
              <div className="mt-1.5 flex flex-wrap gap-1">
                {d.reasons.map((r) => (
                  <span
                    key={r}
                    className="rounded bg-white/5 px-1.5 py-0.5 text-[10px] text-gray-400"
                  >
                    {r}
                  </span>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
