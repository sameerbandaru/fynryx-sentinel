# Fynryx Sentinel

Autonomous application testing with independent verification.

## Requirements

- Docker Engine 29+ and Docker Compose
- Python 3.12 (CI) / 3.14 (local development is supported)
- Node.js 22 LTS (CI) / 24 (local development is supported)
- PostgreSQL 16 (Compose service or a local instance)
- 8 GB RAM minimum for the full stack; 2 GB for the API and database alone

## Local development

```bash
cp .env.example .env        # fill in every CHANGE_ME value
python -m pytest -q         # unit, integration, security, and reliability tests
docker compose up --build   # api, orchestrator, agent, browser, web, demo app
```

The authenticated application is deployed at `sentinel.fynryx.com`. The marketing page
lives in the existing Fynryx website and is not part of this repository.

## Architecture

See `docs/superpowers/specs/2026-12-13-fynryx-sentinel-mvp-design.md` for the full design and
`docs/superpowers/plans/2026-12-13-fynryx-sentinel-mvp.md` for the implementation plan.

## Repository layout

```
apps/web             Next.js authenticated application
apps/demo-booking    Seeded benchmark application
services/api         FastAPI service
services/orchestrator Reliability core and worker
services/agent       Agent runtime, browser layer, verifier
packages/contracts   Versioned JSON Schema and generated types
benchmarks           Benchmark harness, metrics, adjudication
infrastructure       Dockerfiles, Caddy, backups
tests                Cross-service security, reliability, ops, deploy tests
```
