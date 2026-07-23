import {
  RiskDecisionService,
  RiskThresholds,
} from '../src/modules/risk/risk-decision.service';

const thresholds: RiskThresholds = { mlDecline: 0.9, mlReview: 0.5 };

describe('RiskDecisionService', () => {
  const svc = new RiskDecisionService(thresholds);

  describe('DECLINE branch', () => {
    it('declines on ML score alone at/above the decline threshold', () => {
      const out = svc.decide({
        fraud_score: 0.95,
        graph_ring: false,
        similarity_dup: false,
      });
      expect(out.decision).toBe('DECLINE');
      expect(out.reasons).toContain('ml_high');
    });

    it('declines exactly at the decline threshold boundary', () => {
      const out = svc.decide({
        fraud_score: 0.9,
        graph_ring: false,
        similarity_dup: false,
      });
      expect(out.decision).toBe('DECLINE');
    });

    it('escalates REVIEW-band score + graph_ring to DECLINE', () => {
      const out = svc.decide({
        fraud_score: 0.6,
        graph_ring: true,
        similarity_dup: false,
      });
      expect(out.decision).toBe('DECLINE');
      expect(out.reasons).toEqual(
        expect.arrayContaining(['ml_review', 'graph_ring']),
      );
    });

    it('escalates REVIEW-band score + similarity_dup to DECLINE', () => {
      const out = svc.decide({
        fraud_score: 0.5,
        graph_ring: false,
        similarity_dup: true,
      });
      expect(out.decision).toBe('DECLINE');
      expect(out.reasons).toEqual(
        expect.arrayContaining(['ml_review', 'similarity_dup']),
      );
    });
  });

  describe('REVIEW branch', () => {
    it('reviews on ML score in the review band with no corroboration', () => {
      const out = svc.decide({
        fraud_score: 0.7,
        graph_ring: false,
        similarity_dup: false,
      });
      expect(out.decision).toBe('REVIEW');
      expect(out.reasons).toEqual(['ml_review']);
    });

    it('reviews at the review threshold boundary', () => {
      const out = svc.decide({
        fraud_score: 0.5,
        graph_ring: false,
        similarity_dup: false,
      });
      expect(out.decision).toBe('REVIEW');
    });

    it('reviews on graph_ring alone with a low score', () => {
      const out = svc.decide({
        fraud_score: 0.1,
        graph_ring: true,
        similarity_dup: false,
      });
      expect(out.decision).toBe('REVIEW');
      expect(out.reasons).toEqual(['graph_ring']);
    });

    it('reviews on similarity_dup alone with a low score', () => {
      const out = svc.decide({
        fraud_score: 0.0,
        graph_ring: false,
        similarity_dup: true,
      });
      expect(out.decision).toBe('REVIEW');
      expect(out.reasons).toEqual(['similarity_dup']);
    });
  });

  describe('ALLOW branch', () => {
    it('allows when nothing is suspicious', () => {
      const out = svc.decide({
        fraud_score: 0.2,
        graph_ring: false,
        similarity_dup: false,
      });
      expect(out.decision).toBe('ALLOW');
      expect(out.reasons).toEqual([]);
    });

    it('allows just below the review threshold', () => {
      const out = svc.decide({
        fraud_score: 0.4999,
        graph_ring: false,
        similarity_dup: false,
      });
      expect(out.decision).toBe('ALLOW');
    });
  });

  it('respects custom thresholds injected at construction', () => {
    const strict = new RiskDecisionService({ mlDecline: 0.7, mlReview: 0.3 });
    expect(
      strict.decide({ fraud_score: 0.7, graph_ring: false, similarity_dup: false })
        .decision,
    ).toBe('DECLINE');
    expect(
      strict.decide({ fraud_score: 0.3, graph_ring: false, similarity_dup: false })
        .decision,
    ).toBe('REVIEW');
  });
});
