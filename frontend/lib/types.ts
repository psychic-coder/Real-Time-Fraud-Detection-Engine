export type DecisionType = 'ALLOW' | 'REVIEW' | 'DECLINE';

export interface DecisionEvent {
  transaction_id: string;
  account_id: string;
  dest_account_id?: string;
  type: string;
  amount: number;
  fraud_score: number;
  decision: DecisionType;
  reasons: string[];
  graph_ring: boolean;
  similarity_dup: boolean;
  degraded: boolean;
  is_fraud?: number;
  tx_timestamp: string;
  decided_at: string;
  latency_ms: number;
}

export interface RingEvent {
  correlation_id?: string;
  timestamp?: string;
  ring_id: number;
  account_ids: string[];
  size: number;
  density: number;
}

export type ConnectionState = 'connected' | 'reconnecting' | 'disconnected';
