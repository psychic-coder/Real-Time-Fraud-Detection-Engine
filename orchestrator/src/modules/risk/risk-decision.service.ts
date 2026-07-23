// Framework-free risk-merge logic: no Nest/HTTP imports, unit-testable in isolation.
export type Decision = 'ALLOW' | 'REVIEW' | 'DECLINE';

export interface RiskSignals {
  fraud_score: number;
  graph_ring: boolean;
  similarity_dup: boolean;
}

export interface RiskOutcome {
  decision: Decision;
  reasons: string[];
}

export interface RiskThresholds {
  /** score >= this => hard DECLINE on the ML signal alone. */
  mlDecline: number;
  /** score >= this => ML considers the tx suspicious (REVIEW-worthy). */
  mlReview: number;
}

export class RiskDecisionService {
  constructor(private readonly thresholds: RiskThresholds) {}

  /**
   * Policy (named thresholds, no magic numbers):
   *   1. score >= RISK_ML_DECLINE                                  => DECLINE
   *   2. score >= RISK_ML_REVIEW AND (graph_ring OR similarity_dup) => DECLINE
   *      (a moderately-suspicious tx corroborated by a structural or
   *       near-duplicate signal is escalated to a hard block)
   *   3. score >= RISK_ML_REVIEW OR graph_ring OR similarity_dup    => REVIEW
   *   4. otherwise                                                  => ALLOW
   */
  decide(signals: RiskSignals): RiskOutcome {
    const { fraud_score, graph_ring, similarity_dup } = signals;
    const { mlDecline, mlReview } = this.thresholds;

    const reasons: string[] = [];
    if (fraud_score >= mlDecline) {
      reasons.push('ml_high');
    } else if (fraud_score >= mlReview) {
      reasons.push('ml_review');
    }
    if (graph_ring) {
      reasons.push('graph_ring');
    }
    if (similarity_dup) {
      reasons.push('similarity_dup');
    }

    const corroborated = graph_ring || similarity_dup;

    let decision: Decision;
    if (fraud_score >= mlDecline) {
      decision = 'DECLINE';
    } else if (fraud_score >= mlReview && corroborated) {
      decision = 'DECLINE';
    } else if (fraud_score >= mlReview || corroborated) {
      decision = 'REVIEW';
    } else {
      decision = 'ALLOW';
    }

    return { decision, reasons };
  }
}
