// k6 chaos test: hold steady load while the operator kills a dependency
// mid-run, then measure the fail mode and recovery time.
//
// Run (in one terminal):
//   docker compose run --rm k6 run /scripts/k6-chaos-test.js
// Then, ~30s in, in ANOTHER terminal kill a dependency:
//   docker compose stop redis      # or: docker compose stop neo4j
// ...wait ~20s and bring it back:
//   docker compose start redis      # or: docker compose start neo4j
//
// Fail mode measured here (must match the orchestrator's implemented policy):
//   - Redis down  -> scoring/orchestrator cannot read the stream: requests to
//                    /score still return (stateless model) but the pipeline
//                    stalls; error rate on orchestrator /health/decisions rises.
//   - Neo4j down  -> DEGRADED mode: orchestrator drops the graph signal and
//                    keeps deciding on ML (+similarity) alone. This is
//                    fail-OPEN-with-degraded-scoring, NOT fail-closed.
//
// This script records error rate over time and the recovery window (first
// success after a run of failures) so you can fill the README results table.
import http from 'k6/http';
import { check } from 'k6';
import { Rate, Trend, Counter } from 'k6/metrics';

const SCORING_URL = __ENV.SCORING_URL || 'http://scoring-service:8001';
const ORCH_URL = __ENV.ORCH_URL || 'http://orchestrator:3000';

const availability = new Rate('pipeline_available');
const recoveryTrend = new Trend('recovery_gap_ms', true);
const failureEvents = new Counter('failure_events');

export const options = {
  scenarios: {
    steady: {
      executor: 'constant-vus',
      vus: 20,
      duration: '3m', // long enough to stop + start a dependency mid-run
    },
  },
  thresholds: {
    // No hard gate — chaos runs are observational. Numbers go in README.
    pipeline_available: ['rate>0'],
  },
};

// Track transitions from failing -> healthy to estimate recovery time.
let lastFailAt = 0;

function makeTx() {
  return {
    transaction_id: `${__VU}-${__ITER}-${Date.now()}`,
    timestamp: new Date().toISOString(),
    step: 1, type: 'TRANSFER', amount: 5000.0,
    account_id: `C${__VU}`, dest_account_id: `M${__ITER % 500}`,
    old_balance_orig: 5000, new_balance_orig: 0,
    old_balance_dest: 0, new_balance_dest: 5000,
    device_id: `D${__ITER % 100}`, ip_address: '10.0.0.9',
    merchant_category: 'transfer', is_fraud: 0,
  };
}

export default function () {
  const score = http.post(`${SCORING_URL}/score`, JSON.stringify(makeTx()), {
    headers: { 'Content-Type': 'application/json' },
    timeout: '3s',
  });
  const orch = http.get(`${ORCH_URL}/health`, { timeout: '3s' });

  const healthy = score.status === 200 && orch.status === 200;
  availability.add(healthy);
  check(score, { 'scoring reachable': (r) => r.status === 200 });
  check(orch, { 'orchestrator reachable': (r) => r.status === 200 });

  const now = Date.now();
  if (!healthy) {
    if (lastFailAt === 0) failureEvents.add(1);
    lastFailAt = now;
  } else if (lastFailAt !== 0) {
    recoveryTrend.add(now - lastFailAt); // gap since last observed failure
    lastFailAt = 0;
  }
}

export function handleSummary(data) {
  const v = (m, s) => (data.metrics[m] ? data.metrics[m].values[s] : 'n/a');
  const out = [
    '\n=== CHAOS TEST SUMMARY ===',
    `availability:        ${v('pipeline_available', 'rate')}`,
    `failure events:      ${v('failure_events', 'count')}`,
    `recovery gap p95:    ${v('recovery_gap_ms', 'p(95)')} ms`,
    `recovery gap max:    ${v('recovery_gap_ms', 'max')} ms`,
    '(Correlate with the timestamp you ran `docker compose stop/start`.)',
    '==========================\n',
  ].join('\n');
  return { stdout: out };
}
