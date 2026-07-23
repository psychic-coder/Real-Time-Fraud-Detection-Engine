// k6 load test: ramp HTTP load against the hot scoring path and record
// P50/P95/P99 latency at each stage. Run inside the compose network:
//   docker compose run --rm k6 run /scripts/k6-load-test.js
//
// Target is the scoring-service /score endpoint (the ML inference hot path).
// SCORING_URL defaults to the compose service name.
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Trend, Rate } from 'k6/metrics';

const SCORING_URL = __ENV.SCORING_URL || 'http://scoring-service:8001';

const scoreLatency = new Trend('score_latency_ms', true);
const errorRate = new Rate('score_errors');

// Ramp from baseline toward a breaking point. Each stage holds so the
// per-stage percentile summary reflects steady-state, not just the ramp edge.
export const options = {
  stages: [
    { duration: '30s', target: 25 },   // baseline
    { duration: '30s', target: 50 },
    { duration: '30s', target: 100 },
    { duration: '30s', target: 200 },  // push toward the ceiling
    { duration: '30s', target: 400 },
    { duration: '20s', target: 0 },    // ramp down
  ],
  thresholds: {
    // Informational gates; the real numbers go in README results table.
    http_req_duration: ['p(95)<1000', 'p(99)<2000'],
    score_errors: ['rate<0.05'],
  },
};

const TYPES = ['PAYMENT', 'TRANSFER', 'CASH_OUT', 'CASH_IN', 'DEBIT'];

function makeTx() {
  const type = TYPES[Math.floor(Math.random() * TYPES.length)];
  const amount = Math.round(Math.random() * 200000 * 100) / 100;
  const acct = `C${Math.floor(Math.random() * 100000)}`;
  const dest = `M${Math.floor(Math.random() * 100000)}`;
  return {
    transaction_id: `${__VU}-${__ITER}-${Date.now()}`,
    timestamp: new Date().toISOString(),
    step: 1,
    type,
    amount,
    account_id: acct,
    dest_account_id: dest,
    old_balance_orig: amount,
    new_balance_orig: 0,
    old_balance_dest: 0,
    new_balance_dest: amount,
    device_id: `D${Math.floor(Math.random() * 5000)}`,
    ip_address: `10.0.${Math.floor(Math.random() * 255)}.${Math.floor(Math.random() * 255)}`,
    merchant_category: 'electronics',
    is_fraud: 0,
  };
}

export default function () {
  const res = http.post(`${SCORING_URL}/score`, JSON.stringify(makeTx()), {
    headers: { 'Content-Type': 'application/json' },
  });
  scoreLatency.add(res.timings.duration);
  const ok = check(res, {
    'status 200': (r) => r.status === 200,
    'has fraud_score': (r) => {
      try { return typeof r.json('fraud_score') === 'number'; } catch (_) { return false; }
    },
  });
  errorRate.add(!ok);
  sleep(0.1);
}

export function handleSummary(data) {
  const p = (m, s) => (data.metrics[m] ? data.metrics[m].values[s] : 'n/a');
  const line = [
    '\n=== SCORING LOAD TEST SUMMARY ===',
    `requests:      ${p('http_reqs', 'count')}`,
    `error rate:    ${p('score_errors', 'rate')}`,
    `latency p50:   ${p('score_latency_ms', 'med')} ms`,
    `latency p95:   ${p('score_latency_ms', 'p(95)')} ms`,
    `latency p99:   ${p('score_latency_ms', 'p(99)')} ms`,
    '=================================\n',
  ].join('\n');
  return { stdout: line };
}
