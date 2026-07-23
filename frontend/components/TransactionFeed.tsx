'use client';

import { useSocket } from '@/lib/useSocket';
import type { DecisionType } from '@/lib/types';

const DECISION_STYLE: Record<DecisionType, string> = {
  ALLOW: 'text-emerald-300 bg-emerald-500/10 border-emerald-500/30',
  REVIEW: 'text-amber-300 bg-amber-500/10 border-amber-500/30',
  DECLINE: 'text-rose-300 bg-rose-500/10 border-rose-500/30',
};

function shortId(id: string) {
  return id.length > 8 ? `${id.slice(0, 8)}…` : id;
}

function fmtTime(iso: string) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleTimeString();
}

function fmtAmount(n: number) {
  return n.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export default function TransactionFeed() {
  const { decisions } = useSocket();

  return (
    <div className="flex h-full flex-col rounded-lg border border-edge bg-panel">
      <div className="flex items-center justify-between border-b border-edge px-4 py-3">
        <h2 className="text-sm font-semibold text-gray-200">Live Transaction Feed</h2>
        <span className="text-xs text-gray-500">{decisions.length} rows</span>
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        <table className="w-full text-left text-sm">
          <thead className="sticky top-0 bg-panel text-xs uppercase tracking-wide text-gray-500">
            <tr className="border-b border-edge">
              <th className="px-3 py-2 font-medium">Time</th>
              <th className="px-3 py-2 font-medium">Tx</th>
              <th className="px-3 py-2 font-medium">Account</th>
              <th className="px-3 py-2 font-medium">Type</th>
              <th className="px-3 py-2 text-right font-medium">Amount</th>
              <th className="px-3 py-2 text-right font-medium">Score</th>
              <th className="px-3 py-2 font-medium">Decision</th>
            </tr>
          </thead>
          <tbody>
            {decisions.length === 0 && (
              <tr>
                <td colSpan={7} className="px-3 py-10 text-center text-gray-600">
                  Waiting for decisions…
                </td>
              </tr>
            )}
            {decisions.map((d) => (
              <tr
                key={d.transaction_id}
                className="border-b border-edge/60 hover:bg-white/[0.02]"
              >
                <td className="whitespace-nowrap px-3 py-2 text-gray-400">
                  {fmtTime(d.decided_at)}
                </td>
                <td className="px-3 py-2 font-mono text-xs text-gray-300">
                  {shortId(d.transaction_id)}
                </td>
                <td className="px-3 py-2 font-mono text-xs text-gray-300">
                  {d.account_id}
                </td>
                <td className="px-3 py-2 text-gray-400">{d.type}</td>
                <td className="px-3 py-2 text-right tabular-nums text-gray-200">
                  {fmtAmount(d.amount)}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-gray-300">
                  {d.fraud_score.toFixed(2)}
                </td>
                <td className="px-3 py-2">
                  <div className="flex items-center gap-2">
                    <span
                      className={`inline-block rounded border px-2 py-0.5 text-xs font-semibold ${DECISION_STYLE[d.decision] ?? ''}`}
                    >
                      {d.decision}
                    </span>
                    {d.degraded && (
                      <span
                        title="Decision made in degraded mode (an enrichment signal was unavailable)"
                        className="inline-block rounded border border-orange-500/40 bg-orange-500/10 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-orange-300"
                      >
                        Degraded
                      </span>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
