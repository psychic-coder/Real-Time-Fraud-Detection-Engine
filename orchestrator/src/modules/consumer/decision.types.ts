import { Decision } from '../risk/risk-decision.service';

/** Scored event consumed from stream:scored (`data` JSON per contract). */
export interface ScoredEvent {
  transaction_id: string;
  timestamp: string;
  account_id: string;
  dest_account_id: string;
  type: string;
  amount: number;
  device_id: string;
  fraud_score: number;
  ml_flag: boolean;
  is_fraud: number;
}

/** Decision event produced to stream:decisions + WS 'decision' (contract schema). */
export interface DecisionEvent {
  transaction_id: string;
  account_id: string;
  dest_account_id: string;
  type: string;
  amount: number;
  fraud_score: number;
  decision: Decision;
  reasons: string[];
  graph_ring: boolean;
  similarity_dup: boolean;
  degraded: boolean;
  is_fraud: number;
  tx_timestamp: string;
  decided_at: string;
  latency_ms: number;
}
