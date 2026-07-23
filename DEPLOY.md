# Deploying to Fly.io

No AWS/cloud VMs. Each app service becomes its own Fly app; the stateful
backends move to managed free tiers:

| Local (compose) | Managed in prod |
|---|---|
| `redis` container | **Upstash Redis** (`rediss://…`) |
| `neo4j` container | **Neo4j Aura Free** (`neo4j+s://…`) |
| `qdrant` container | **Qdrant Cloud Free** (`https://…:6333` + API key) |
| `scoring-service` | Fly app `fraud-scoring` |
| `graph-service` | Fly app `fraud-graph` |
| `similarity-service` | Fly app `fraud-similarity` |
| `orchestrator` | Fly app `fraud-orchestrator` |
| `frontend` | Fly app `fraud-frontend` |

Fly apps in the same org share a private `*.internal` network, so
service-to-service calls use `http://fraud-graph.internal:8002` etc. Only the
orchestrator and frontend need public HTTPS.

## Env vars that MUST change from compose values

These are compose **service names** locally and must be repointed to managed
endpoints / Fly internal DNS in prod. Set them as Fly secrets, never in
`fly.toml`:

```bash
# --- scoring, graph, similarity, orchestrator all need Redis ---
fly secrets set REDIS_HOST=<upstash-host> REDIS_PORT=6379 \
  REDIS_URL="rediss://default:<password>@<upstash-host>:6379" -a <app>
# (update the redis clients to use REDIS_URL/TLS in prod)

# --- graph-service ---
fly secrets set NEO4J_URI="neo4j+s://<dbid>.databases.neo4j.io" \
  NEO4J_USER=neo4j NEO4J_PASSWORD=<aura-password> -a fraud-graph

# --- similarity-service ---
fly secrets set QDRANT_HOST="<cluster>.qdrant.io" QDRANT_PORT=6333 \
  QDRANT_API_KEY=<key> -a fraud-similarity

# --- orchestrator: point enrichment at Fly internal DNS, NOT compose names ---
fly secrets set \
  GRAPH_SERVICE_URL="http://fraud-graph.internal:8002" \
  SIMILARITY_SERVICE_URL="http://fraud-similarity.internal:8003" \
  REDIS_URL="rediss://…" -a fraud-orchestrator

# --- frontend: browser-facing, use the PUBLIC orchestrator URL ---
fly secrets set \
  NEXT_PUBLIC_ORCHESTRATOR_WS="wss://fraud-orchestrator.fly.dev" \
  NEXT_PUBLIC_ORCHESTRATOR_HTTP="https://fraud-orchestrator.fly.dev" -a fraud-frontend
```

Locally these point at `redis`, `neo4j`, `qdrant`, `graph-service:8002`,
`similarity-service:8003`, `ws://localhost:3000`. **Do not ship the compose
values.**

## fly.toml — scoring-service (`scoring-service/fly.toml`)

```toml
app = "fraud-scoring"
primary_region = "iad"

[build]
  dockerfile = "Dockerfile"

[http_service]
  internal_port = 8001
  force_https = true
  auto_stop_machines = true
  auto_start_machines = true
  min_machines_running = 1

[[http_service.checks]]
  path = "/health"
  interval = "15s"
  timeout = "5s"

[[vm]]
  memory = "512mb"
  cpus = 1
```

## fly.toml — graph-service (`graph-service/fly.toml`)

```toml
app = "fraud-graph"
primary_region = "iad"

[build]
  dockerfile = "Dockerfile"

[http_service]
  internal_port = 8002
  force_https = true
  min_machines_running = 1

[[http_service.checks]]
  path = "/health"

[[vm]]
  memory = "512mb"
  cpus = 1
```

## fly.toml — similarity-service (`similarity-service/fly.toml`)

```toml
app = "fraud-similarity"
primary_region = "iad"

[build]
  dockerfile = "Dockerfile"

[http_service]
  internal_port = 8003
  force_https = true
  min_machines_running = 1

[[http_service.checks]]
  path = "/health"

[[vm]]
  memory = "512mb"
  cpus = 1
```

## fly.toml — orchestrator (`orchestrator/fly.toml`)

```toml
app = "fraud-orchestrator"
primary_region = "iad"

[build]
  dockerfile = "Dockerfile"

[http_service]
  internal_port = 3000
  force_https = true
  min_machines_running = 1

[[http_service.checks]]
  path = "/health"

[[vm]]
  memory = "512mb"
  cpus = 1
```

## fly.toml — frontend (`frontend/fly.toml`)

```toml
app = "fraud-frontend"
primary_region = "iad"

[build]
  dockerfile = "Dockerfile"
  [build.args]
    # Public orchestrator URL is baked at build time for NEXT_PUBLIC_*.
    NEXT_PUBLIC_ORCHESTRATOR_WS = "wss://fraud-orchestrator.fly.dev"
    NEXT_PUBLIC_ORCHESTRATOR_HTTP = "https://fraud-orchestrator.fly.dev"

[http_service]
  internal_port = 3001
  force_https = true
  min_machines_running = 1

[[vm]]
  memory = "512mb"
  cpus = 1
```

## Deploy order

1. Provision Upstash / Aura / Qdrant Cloud, collect connection strings.
2. `cd scoring-service && fly launch --no-deploy` (repeat per service), set
   secrets above, then `fly deploy` each.
3. Deploy `orchestrator` and `frontend` last (they depend on the others'
   internal DNS + public URLs).
4. The **simulator** is a load generator — run it locally against prod Redis
   (`REDIS_URL=rediss://…`) or deploy it as a `min_machines_running = 0` Fly
   app you start on demand. It should not run continuously in prod.

Note: WebSocket support on Fly works over the standard `[http_service]` — no
extra config; the frontend connects to `wss://fraud-orchestrator.fly.dev`.
