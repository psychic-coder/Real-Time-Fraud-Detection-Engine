'use client';

import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { io, type Socket } from 'socket.io-client';
import { ORCHESTRATOR_SOCKET_URL, MAX_FEED_ROWS } from './config';
import type { ConnectionState, DecisionEvent } from './types';

interface SocketContextValue {
  status: ConnectionState;
  decisions: DecisionEvent[];
  lastEventAt: number | null;
}

const SocketContext = createContext<SocketContextValue>({
  status: 'disconnected',
  decisions: [],
  lastEventAt: null,
});

function normalize(raw: unknown): DecisionEvent | null {
  if (!raw || typeof raw !== 'object') return null;
  const d = raw as Record<string, unknown>;
  if (typeof d.transaction_id !== 'string') return null;
  return {
    transaction_id: d.transaction_id,
    account_id: String(d.account_id ?? ''),
    dest_account_id:
      typeof d.dest_account_id === 'string' ? d.dest_account_id : undefined,
    type: String(d.type ?? ''),
    amount: Number(d.amount ?? 0),
    fraud_score: Number(d.fraud_score ?? 0),
    decision: (d.decision as DecisionEvent['decision']) ?? 'ALLOW',
    reasons: Array.isArray(d.reasons) ? (d.reasons as string[]) : [],
    graph_ring: Boolean(d.graph_ring),
    similarity_dup: Boolean(d.similarity_dup),
    degraded: Boolean(d.degraded),
    is_fraud: typeof d.is_fraud === 'number' ? d.is_fraud : undefined,
    tx_timestamp: String(d.tx_timestamp ?? ''),
    decided_at: String(d.decided_at ?? new Date().toISOString()),
    latency_ms: Number(d.latency_ms ?? 0),
  };
}

export function SocketProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<ConnectionState>('disconnected');
  const [decisions, setDecisions] = useState<DecisionEvent[]>([]);
  const [lastEventAt, setLastEventAt] = useState<number | null>(null);
  const socketRef = useRef<Socket | null>(null);

  useEffect(() => {
    const socket = io(ORCHESTRATOR_SOCKET_URL, {
      transports: ['websocket', 'polling'],
      reconnection: true,
      reconnectionAttempts: Infinity,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 5000,
      timeout: 8000,
    });
    socketRef.current = socket;

    socket.on('connect', () => setStatus('connected'));
    socket.on('disconnect', () => setStatus('reconnecting'));
    socket.io.on('reconnect_attempt', () => setStatus('reconnecting'));
    socket.io.on('reconnect', () => setStatus('connected'));
    socket.io.on('error', () => setStatus('reconnecting'));
    socket.on('connect_error', () => setStatus('reconnecting'));

    const onDecision = (raw: unknown) => {
      const evt = normalize(raw);
      if (!evt) return;
      setLastEventAt(Date.now());
      setDecisions((prev) => [evt, ...prev].slice(0, MAX_FEED_ROWS));
    };
    socket.on('decision', onDecision);

    return () => {
      socket.off('decision', onDecision);
      socket.close();
      socketRef.current = null;
    };
  }, []);

  return (
    <SocketContext.Provider value={{ status, decisions, lastEventAt }}>
      {children}
    </SocketContext.Provider>
  );
}

export function useSocket() {
  return useContext(SocketContext);
}
