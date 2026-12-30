# ResearchForge AI Web API Reference (`/api/v1/*`)

Bound strictly to `127.0.0.1:8000` (localhost-only, `X-Request-ID`, `X-Content-Type-Options: nosniff`).

- `GET /api/v1/health` — runtime mode, promoted model count
- `GET /api/v1/capabilities` — honest operational status per module
- `GET /api/v1/overview` — real SQLite counts, recent experiments, registered models, sandbox status, annotation progress
- `GET /api/v1/experiments?dataset=&model=&status=&search=` — 204 verified runs with metrics
- `GET /api/v1/models` — 4 registered artifacts (`EVALUATED` / `REJECTED`)
- `GET /api/v1/datasets` — SciFact v2 (`868`) + SQLite v9 pools (`1,447`)
- `GET /api/v1/memory?search=` — 45 persistent research memories
- `GET /api/v1/knowledge-graph` — bounded real SVG graph nodes/edges from SQLite
- `GET /api/v1/sandbox` — live `execution_readiness.json`
- `GET /api/v1/annotations/queue?filter=&search=&pilot=0|1&strategy=` — blind queue (304 records)
- `GET /api/v1/annotations/assist/<record_id>` — explicit opt-in deterministic assistance (Mode B)
- `POST /api/v1/annotations` — append-only SQLite `v11.0.0` annotation revision
