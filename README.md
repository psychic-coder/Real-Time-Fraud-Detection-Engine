# Real-Time Fraud & Ring Detection Engine

A streaming, microservice fraud-detection pipeline that scores every transaction
in real time and cross-checks it against two independent fraud signals — an
**online-learning ML model**, a **graph ring detector**, and a **vector
similarity (synthetic-identity) detector** — then merges them into a single
`ALLOW / REVIEW / DECLINE` decision and streams the result to a live dashboard.

The entire system — Redis, Neo4j, Qdrant, five application services, and a k6
load runner — comes up from a single `docker compose up --build`. Nothing is
installed on the host.

---

## Table of contents

1. [What it does](#what-it-does)
2. [Architecture](#architecture)
3. [The three fraud signals](#the-three-fraud-signals)
4. [Data flow & event contract](#data-flow--event-contract)
5. [Services](#services)
6. [Repository layout](#repository-layout)
7. [Quick start](#quick-start)
8. [Configuration](#configuration)
9. [The dataset (PaySim)](#the-dataset-paysim)
10. [Per-phase verification](#per-phase-verification)
11. [Running the tests](#running-the-tests)
12. [Load & chaos testing](#load--chaos-testing)
13. [Design decisions & thresholds](#design-decisions--thresholds)
14. [Failure behavior (degraded mode)](#failure-behavior-degraded-mode)
15. [Scaling model](#scaling-model)
16. [Ports & endpoints](#ports--endpoints)
17. [Troubleshooting](#troubleshooting)
18. [Deployment](#deployment)
19. [Results](#results)

---

## What it does

A transaction simulator emits PaySim-shaped payment events into a Redis Stream.
Three consumer groups read the same stream in parallel, each producing an
independent fraud signal:

- **ML score** — a River online classifier that learns incrementally from the
  ground-truth label on every transaction (`predict_proba_one` then `learn_one`).
- **Graph ring flag** — accounts, devices, and IPs are written to Neo4j; a
  scheduled Louvain community-detection job surfaces dense clusters of accounts
  sharing devices/IPs (money-mule / fraud-ring structure).
- **Similarity flag** — each transaction is embedded and looked up in Qdrant;
  near-duplicate fingerprints indicate synthetic-identity reuse.

The NestJS **orchestrator** consumes the ML-scored stream, enriches each event
with the graph and similarity signals (each call wrapped in a circuit breaker),
merges everything into a final decision, and broadcasts it over WebSocket. The
Next.js **dashboard** renders the live feed, the flagged panel, a force-directed
ring visualization, and throughput/latency metrics.

---

## Architecture

```mermaid
flowchart LR
  SIM["simulator<br/>(PaySim-grounded generator)"]
  R[("Redis Streams")]
  SC["scoring-service<br/>FastAPI + River"]
  GR["graph-service<br/>Neo4j + Louvain/GDS"]
  SM["similarity-service<br/>Qdrant"]
  OR["orchestrator<br/>NestJS · risk merge · circuit breaker"]
  FE["frontend<br/>Next.js dashboard"]
  NEO[("Neo4j")]
  QD[("Qdrant")]

  SIM -->|stream:transactions| R
  R -->|cg-scoring| SC
  R -->|cg-graph| GR
  R -->|cg-similarity| SM
  SC -->|stream:scored| R
  GR -->|"graph:flagged-accounts (hash)"| R
  SM -->|"similarity:tx:* (keys)"| R
  R -->|cg-orchestrator| OR
  OR -.->|HTTP /enrich + circuit breaker| GR
  OR -.->|HTTP /enrich + circuit breaker| SM
  OR -->|stream:decisions| R
  OR -->|WebSocket + REST| FE
  GR --- NEO
  SM --- QD
```

**Two enrichment paths, on purpose.** Graph and similarity services keep their
heavy state (the graph, the vector index) and publish fast lookup results into
Redis. The orchestrator reads the scored stream and calls the two services'
`/enrich` HTTP endpoints — each behind an `opossum` circuit breaker — so a slow
or dead enrichment service trips the breaker and the pipeline degrades to
ML-only scoring instead of stalling.

---

## The three fraud signals

| Signal | Service | Technique | Catches |
|---|---|---|---|
| **Behavioral** | scoring-service | River online logistic regression on transaction + balance-error features | Anomalous single transactions; adapts as fraud patterns drift |
| **Relational** | graph-service | Neo4j + GDS Louvain community detection | Fraud rings / mule networks sharing devices & IPs |
| **Identity** | similarity-service | Qdrant cosine nearest-neighbor on fingerprint embeddings | Synthetic-identity reuse / near-duplicate accounts |

No single signal is trusted alone — the orchestrator's merge policy requires
corroboration for the harshest actions (see [thresholds](#design-decisions--thresholds)).

---

## Data flow & event contract

All inter-service events flow through Redis Streams. Each stream entry has a
single field `data` holding a JSON string. Consumers use **consumer groups**
(`XREADGROUP` + `XACK`) so replicas share the load without double-processing.

| Stream | Producer | Consumer group(s) | Payload |
|---|---|---|---|
| `stream:transactions` | simulator | `cg-scoring`, `cg-graph`, `cg-similarity` | Transaction event |
| `stream:scored` | scoring-service | `cg-orchestrator` | Scored event |
| `stream:graph-flags` | graph-service | (frontend via `/rings`) | Ring event |
| `stream:similarity-flags` | similarity-service | — | Similarity flag |
| `stream:decisions` | orchestrator | (frontend via WS / `/decisions/recent`) | Decision event |

Plus two Redis enrichment structures:
- `graph:flagged-accounts` — hash `account_id -> {ring_id, size, density}`, rewritten each Louvain run.
- `similarity:tx:<transaction_id>` — per-transaction similarity result, TTL 300s.

**Transaction event**
```json
{"transaction_id":"uuid","timestamp":"ISO8601","step":1,
 "type":"PAYMENT|TRANSFER|CASH_OUT|CASH_IN|DEBIT","amount":1234.56,
 "account_id":"C123","dest_account_id":"M456",
 "old_balance_orig":0.0,"new_balance_orig":0.0,
 "old_balance_dest":0.0,"new_balance_dest":0.0,
 "device_id":"D789","ip_address":"10.0.0.1",
 "merchant_category":"electronics","is_fraud":0}
```

**Scored event**
```json
{"transaction_id":"uuid","timestamp":"ISO8601","account_id":"C123",
 "dest_account_id":"M456","type":"PAYMENT","amount":1234.56,
 "device_id":"D789","fraud_score":0.87,"ml_flag":true,"is_fraud":0}
```

**Decision event** (also emitted over WebSocket as a `decision` message)
```json
{"transaction_id":"uuid","account_id":"C123","dest_account_id":"M456",
 "type":"PAYMENT","amount":1234.56,"fraud_score":0.87,
 "decision":"ALLOW|REVIEW|DECLINE","reasons":["ml_high","graph_ring"],
 "graph_ring":true,"similarity_dup":false,"degraded":false,
 "is_fraud":0,"tx_timestamp":"ISO8601","decided_at":"ISO8601","latency_ms":42}
```

---

## Services

| Service | Stack | Responsibility |
|---|---|---|
| **simulator** | Python | Generates PaySim-grounded transactions (or replays a real PaySim CSV) into `stream:transactions` at a configurable TPS. |
| **scoring-service** | Python · FastAPI · River | Consumer-group scoring with an online-learning feedback loop; writes `stream:scored`. Exposes `POST /score`. |
| **graph-service** | Python · FastAPI · Neo4j · GDS | Upserts Account/Device/IP graph; scheduled Louvain flags rings; exposes `GET /enrich/account/{id}`. |
| **similarity-service** | Python · FastAPI · Qdrant | Feature-hash embedding + cosine NN; flags near-duplicates; exposes `GET /enrich/transaction/{id}`. |
| **orchestrator** | NestJS (strict TS) | Merges the three signals via a circuit-breaker-protected pipeline; REST + Swagger + WebSocket. |
| **frontend** | Next.js · Tailwind | Live dashboard: feed, flagged panel, ring graph, metrics; WS auto-reconnect. |

Every service ships: a `/health` endpoint, structured JSON logs
(`{timestamp, service, level, message, ...ids}`), typed IO (Pydantic /
class-validator DTOs), a multi-stage Dockerfile (clean prod runtime + separate
test stage), and a per-service `.env.example`. All business logic (online
learning, ring flagging, risk merge) lives in framework-free modules with their
own unit tests.

---

## Repository layout

```
fraud-detection-engine/
├── docker-compose.yml            # all 12 containers, healthchecks, volumes, network
├── docker-compose.minimal.yml    # low-spec overlay (trimmed Neo4j + lower TPS)
├── docker-compose.test.yml       # overlay that builds each service's `test` stage
├── .env.example                  # every variable, documented
├── README.md
├── DEPLOY.md                     # Fly.io per-service fly.toml + managed-service env swaps
├── data/                         # optional: drop paysim.csv here
├── simulator/          src/ tests/  Dockerfile
├── scoring-service/    app/{core,models,consumers} tests/  Dockerfile
├── graph-service/      app/{core,db,services,consumers} tests/  Dockerfile
├── similarity-service/ app/{core,db,consumers} tests/  Dockerfile
├── orchestrator/       src/{modules,gateways,dto,common,config} test/  Dockerfile
├── frontend/           app/ components/ lib/  Dockerfile
└── load-testing/       k6-load-test.js  k6-chaos-test.js
```

---

## Quick start

```bash
cp .env.example .env
docker compose up --build
```

Then open the dashboard at **http://localhost:3001**. The simulator starts
automatically and begins streaming transactions; scored decisions appear in the
feed within seconds.

Low-spec machine (trims Neo4j heap and simulator TPS):
```bash
docker compose -f docker-compose.yml -f docker-compose.minimal.yml up --build
```

Stop and wipe (named volumes persist graph/vector data across normal restarts):
```bash
docker compose down            # keeps volumes
docker compose down -v         # also removes Neo4j/Qdrant/Redis volumes
```

---

## Configuration

All configuration is environment-driven via the root `.env` (copied from
`.env.example`), which `docker compose` injects into every service. No hosts,
ports, or secrets are hardcoded. Highlights:

| Variable | Default | Meaning |
|---|---|---|
| `TPS` | `50` | Transactions/second the simulator emits |
| `PAYSIM_CSV` | _(empty)_ | Mounted path to a real PaySim CSV; empty ⇒ synthetic generator |
| `ML_REVIEW_THRESHOLD` | `0.5` | ML score at/above which a transaction is ML-flagged |
| `LOUVAIN_INTERVAL_SECONDS` | `30` | How often ring detection runs |
| `RING_MIN_SIZE` / `RING_MIN_DENSITY` | `3` / `0.4` | Ring-candidate thresholds |
| `SIMILARITY_THRESHOLD` | `0.92` | Cosine similarity to flag a near-duplicate |
| `RISK_ML_DECLINE` / `RISK_ML_REVIEW` | `0.9` / `0.5` | Orchestrator merge thresholds |
| `CIRCUIT_BREAKER_TIMEOUT_MS` | `2000` | Enrichment call timeout before the breaker trips |
| `NEO4J_server_memory_heap_max__size` | `512m` | Explicit Neo4j cap (won't eat a laptop) |

See `.env.example` for the full, commented list.

---

## The dataset (PaySim)

The simulator defaults to a **PaySim-grounded synthetic generator** so a clean
clone runs with zero external downloads. Its distributions mirror the real
[PaySim dataset](https://www.kaggle.com/datasets/ealaxi/paysim1): the transaction
type mix, per-type log-normal amount distributions, and the fact that fraud
occurs almost exclusively in `TRANSFER` and `CASH_OUT` (≈0.13% overall).
Device/IP/merchant fields (which PaySim lacks) are synthesized deterministically
from a bounded pool per account, so device/IP reuse manufactures the ring and
near-duplicate structure the graph and similarity layers detect.

To replay the **real** PaySim CSV instead:
```bash
mkdir -p data && cp /path/to/PS_*.csv data/paysim.csv
# in .env:
PAYSIM_CSV=/data/paysim.csv
docker compose up --build simulator
```

---

## Per-phase verification

The system was built in phases; each has a self-contained check.

**Phase 1 — ingestion + scoring**
```bash
docker compose exec redis redis-cli XLEN stream:transactions      # grows
docker compose exec redis redis-cli XREVRANGE stream:scored + - COUNT 3
# entries contain transaction_id, fraud_score (0..1), ml_flag
```

**Phase 2 — graph rings**
```bash
docker compose exec graph-service python -m app.trigger_detection  # prints flagged clusters + correlation_id
```
Then in Neo4j Browser (http://localhost:7474, `neo4j`/`fraudpass123`):
```cypher
MATCH (a:Account) WHERE a.ring_id IS NOT NULL
RETURN a.ring_id AS ring, collect(a.id)[..10] AS members, count(*) AS size
ORDER BY size DESC;
```

**Phase 3 — similarity**
```bash
docker compose exec similarity-service python -m app.demo_lookup   # prints a synthetic-pattern tx + near-duplicates with cosine scores
```

**Phase 4 — orchestrator + degraded mode**
```bash
npx wscat -c ws://localhost:3000                 # live decision stream
docker compose stop graph-service                # trip the graph breaker
docker compose logs -f orchestrator | grep -i degraded   # decisions keep flowing on ML alone
docker compose start graph-service
```

**Phase 5 — dashboard**: open http://localhost:3001 — feed, flagged panel,
ring graph, and metrics update live; the connection indicator shows reconnect
behavior if you restart the orchestrator.

---

## Running the tests

Business logic (online learning, ring flagging, risk merge, embeddings) is unit
tested. Tests run in each service's **`test` build stage** (dev deps stay out of
the production image) via the test overlay:

```bash
# --build builds the `test` stage (dev deps + tests) under a separate image tag,
# leaving the clean runtime images that `docker compose up` uses untouched.
T="docker compose -f docker-compose.yml -f docker-compose.test.yml"
$T run --build --rm simulator          pytest
$T run --build --rm scoring-service     pytest
$T run --build --rm graph-service       pytest
$T run --build --rm similarity-service  pytest
$T run --build --rm orchestrator        npm test
```

What's covered:
- **scoring-service** — `predict_proba_one` stays in [0,1]; `learn_one` provably moves P(fraud) the right way on a separable pattern; feature mapping.
- **graph-service** — Louvain-cluster flagging: dense clique ⇒ ring, sparse pair ⇒ not, respects size/density thresholds (in-memory graph fixture, no live Neo4j).
- **similarity-service** — embedding determinism and cosine behavior.
- **orchestrator** — every ALLOW/REVIEW/DECLINE branch of the risk merge, and the circuit-breaker fallback (reject + timeout ⇒ null signal + degraded flag).
- **simulator** — schema validity, deterministic seeding, fraud prevalence, CSV mapping.

---

## Load & chaos testing

k6 runs as a container behind the `testing` profile.

```bash
# ramp TPS, record P50/P95/P99 latency on the scoring hot path
docker compose --profile testing run --rm k6 run /scripts/k6-load-test.js

# steady load while you kill a dependency in another terminal
docker compose --profile testing run --rm k6 run /scripts/k6-chaos-test.js
#   docker compose stop redis   ;  docker compose start redis
#   docker compose stop neo4j   ;  docker compose start neo4j
```

The chaos script records availability and recovery gap; correlate with the
timestamp you ran `stop`/`start`. Paste real numbers into [Results](#results) —
do not fabricate them.

---

## Design decisions & thresholds

Thresholds are env-configurable named constants, not inline magic numbers.

**ML flag** — `fraud_score >= ML_REVIEW_THRESHOLD (0.5)` marks a transaction as
ML-suspicious. 0.5 is the natural logistic decision boundary; tune against your
precision/recall target.

**Ring detection** — a Louvain community is a ring candidate when
`size >= RING_MIN_SIZE (3)` **and** intra-community edge
`density >= RING_MIN_DENSITY (0.4)`. Rationale: fraud rings are small, tightly
interconnected clusters of accounts sharing a handful of devices/IPs; a size
floor removes coincidental pairs and a density floor removes loosely-connected
communities that Louvain groups for modularity but aren't collusive.

**Similarity flag** — cosine `>= SIMILARITY_THRESHOLD (0.92)`. High by design:
feature-hash fingerprints of genuinely distinct transactions rarely exceed ~0.9,
so 0.92 targets true near-duplicate reuse and keeps false positives low.

**Risk merge** (orchestrator) — no single soft signal auto-declines:
```
score >= RISK_ML_DECLINE (0.9)                                  -> DECLINE
score >= RISK_ML_REVIEW (0.5) AND (graph_ring OR similarity_dup) -> DECLINE
score >= RISK_ML_REVIEW (0.5)  OR  graph_ring OR similarity_dup   -> REVIEW
otherwise                                                        -> ALLOW
```
A very high ML score declines on its own; a merely suspicious score declines
only when corroborated by a structural signal; anything mildly suspicious goes
to human review rather than being auto-blocked.

---

## Failure behavior (degraded mode)

The fail mode is **fail-open with degraded scoring** — explicitly implemented,
not improvised.

- **graph-service or similarity-service down/slow** — its `opossum` circuit
  breaker trips after `CIRCUIT_BREAKER_TIMEOUT_MS`; the orchestrator drops that
  signal, sets `degraded: true`, logs a structured `"degraded mode"` warning,
  and keeps deciding on the remaining signals (ML alone in the worst case). No
  transaction stalls.
- **Redis down** — producers/consumers cannot read/write the streams; the
  pipeline pauses and resumes automatically when Redis returns (consumer groups
  replay unacked entries). The stateless model endpoint still answers.
- **Neo4j / Qdrant down** — only the corresponding enrichment degrades; scoring
  and the rest of the pipeline continue.

---

## Scaling model

Every application service is **stateless and horizontally scalable**. All shared
state lives in Redis / Neo4j / Qdrant — never in a process global.

```bash
docker compose up --build --scale scoring-service=3 --scale similarity-service=2
```

Redis Streams **consumer groups** distribute stream entries across replicas so
three scoring replicas process disjoint transactions with no double-scoring;
each replica uses a unique consumer name and `XACK`s what it handles.

---

## Ports & endpoints

| Service | URL |
|---|---|
| Frontend dashboard | http://localhost:3001 |
| Orchestrator REST / Swagger | http://localhost:3000/api |
| Orchestrator WebSocket | ws://localhost:3000 |
| scoring-service (Swagger) | http://localhost:8001/docs |
| graph-service (Swagger) | http://localhost:8002/docs |
| similarity-service (Swagger) | http://localhost:8003/docs |
| Neo4j Browser | http://localhost:7474 (`neo4j` / `fraudpass123`) |
| Qdrant dashboard | http://localhost:6333/dashboard |
| Redis | localhost:6379 |

Orchestrator REST: `GET /health`, `GET /decisions/recent`, `GET /rings`,
`GET /stats`.

---

## Troubleshooting

- **Neo4j slow to become healthy** — GDS loads on boot; the healthcheck allows a
  40s `start_period`. On low RAM use the `docker-compose.minimal.yml` overlay.
- **`docker compose up` on a low-spec laptop** — use the minimal overlay; Neo4j
  is the heaviest container.
- **No decisions in the dashboard** — check the simulator is emitting
  (`redis-cli XLEN stream:transactions`) and the orchestrator is healthy
  (`docker compose ps`). The dashboard's connection indicator shows WS state.
- **Ring graph empty** — Louvain runs every `LOUVAIN_INTERVAL_SECONDS`; trigger
  it immediately with `docker compose exec graph-service python -m app.trigger_detection`.
- **Port already in use** — override the `*_PORT` variables in `.env`.

---

## Deployment

Local dev is 100% Docker with no cloud dependency. For a managed deployment,
[`DEPLOY.md`](./DEPLOY.md) gives per-service `fly.toml` configs for Fly.io and
the exact env-var swaps from compose service-names to managed backends
(Upstash Redis, Neo4j Aura, Qdrant Cloud), including which values **must** change
from their local defaults.

---

## Results

Populate from your own runs — these are intentionally left as placeholders, not
fabricated.

| Scenario | Throughput ceiling (TPS) | P50 | P95 | P99 | Recovery time |
|---|---|---|---|---|---|
| Baseline load | _TBD_ | _TBD_ | _TBD_ | _TBD_ | — |
| Redis kill | — | — | — | — | _TBD_ |
| Neo4j kill (degraded mode) | _TBD_ | _TBD_ | _TBD_ | _TBD_ | _TBD_ |

Model quality (against PaySim labels), fill in after a run:

| Metric | Value |
|---|---|
| Precision | _TBD_ |
| Recall | _TBD_ |
| Rings detected | _TBD_ |
