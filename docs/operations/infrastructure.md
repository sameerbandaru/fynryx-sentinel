# Infrastructure Preflight

## Current report (2026-12-13)

```json
{
  "disk_free_gb": 0.5,
  "disk_min_gb": 15,
  "disk_preferred_gb": "30-50",
  "docker_available": false,
  "ram_gb": null,
  "cpu_count": 8,
  "ports": {"80": false, "443": false, "5432": true, "6379": true, "9000": false, "9001": false},
  "dependencies": {"python": "3.14.5", "node": true, "docker": true, "npx": true},
  "blocked": true
}
```

**Status: BLOCKED.** Disk is below the 15 GB minimum and the Docker daemon is unavailable.
Tasks that require images, Compose, or browser execution are marked BLOCKED, not complete.

## Cleanup candidates inspected (nothing deleted)

| Candidate | Approx size | Safe? |
|---|---|---|
| Docker build cache | ~3.3 GB | safe cache prune |
| Dangling images | 0 B | safe |
| `sentinel-browser:test` | 3.3 GB | reproducible from Dockerfile; already removed |
| `uv` cache | ~989 MB | safe cache clean (performed) |
| `pnpm` store | unknown | safe store prune |
| `sd-di-api`, `pgsty/*`, `node:20-bookworm` | ~2.4 GB | **not ours — requires authorization** |
| Docker volumes | ~1.8 GB | **requires authorization** |
| Local PostgreSQL data | unknown | **requires authorization** |

## Rules

- No user files, databases, Docker volumes, existing project images, or containers are deleted
  without explicit authorization.
- Cleanup candidates are reported before any cleanup.
- A task that cannot be executed or tested is marked **BLOCKED**.
- Minimum free disk: 15 GB. Preferred working headroom: 30–50 GB.

## Unblock sequence

1. Free disk to ≥15 GB (preferably 30–50 GB) or authorize specific cleanup candidates.
2. Start Docker Desktop and confirm `docker info` succeeds.
3. Rebuild `sentinel-browser:test`.
4. Install Playwright Chromium.
5. `docker compose build && docker compose up -d`.
6. Verify `/ready` returns 200.
