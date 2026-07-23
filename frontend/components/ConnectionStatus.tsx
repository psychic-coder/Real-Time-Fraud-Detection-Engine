'use client';

import { useEffect, useState } from 'react';
import { useSocket } from '@/lib/useSocket';

const META: Record<
  string,
  { label: string; dot: string; text: string }
> = {
  connected: { label: 'Connected', dot: 'bg-emerald-400', text: 'text-emerald-300' },
  reconnecting: { label: 'Reconnecting', dot: 'bg-amber-400', text: 'text-amber-300' },
  disconnected: { label: 'Disconnected', dot: 'bg-rose-500', text: 'text-rose-300' },
};

export default function ConnectionStatus() {
  const { status, lastEventAt } = useSocket();
  const [staleFor, setStaleFor] = useState<number | null>(null);

  useEffect(() => {
    const t = setInterval(() => {
      setStaleFor(lastEventAt ? Math.floor((Date.now() - lastEventAt) / 1000) : null);
    }, 1000);
    return () => clearInterval(t);
  }, [lastEventAt]);

  const meta = META[status] ?? META.disconnected;

  return (
    <div className="flex items-center gap-3 rounded-lg border border-edge bg-panel px-3 py-2">
      <span className="relative flex h-2.5 w-2.5">
        {status === 'reconnecting' && (
          <span className={`absolute inline-flex h-full w-full animate-ping rounded-full ${meta.dot} opacity-75`} />
        )}
        <span className={`relative inline-flex h-2.5 w-2.5 rounded-full ${meta.dot}`} />
      </span>
      <span className={`text-sm font-medium ${meta.text}`}>{meta.label}</span>
      <span className="text-xs text-gray-500">
        {staleFor === null
          ? 'awaiting first event'
          : staleFor < 5
            ? 'live'
            : `last event ${staleFor}s ago`}
      </span>
    </div>
  );
}
