# Plane and GitHub (`gh`) integration evidence — 2026-12-21

## Automated checks

- `python -m pytest tests/ops/test_pr_intelligence.py tests/ops/test_gate_report.py tests/ops/test_plane_integration.py tests/ops/test_github_integrations.py services/api/tests -q`
  — **80 passed** (local PostgreSQL `sentinel_test`, 2026-12-21).
- `python -m ruff check services tests scripts packages` — clean.
- Migration chain on a fresh PostgreSQL database: `alembic upgrade head`
  reached revision `0006` (26 public tables, `integration_links` present,
  `findings` has `assertion`, `expectation_status`, `expectation_source`,
  `verification_reason`); `alembic downgrade base` succeeded. The initial
  migration was frozen to a static snapshot so later migrations no longer
  collide with evolving ORM metadata.

## Live Plane check (self-hosted)

- `scripts/plane_sync.py` dry-run against `https://jira.fynryx.com` (workspace
  `fynryx`, project `Livraah`) listed existing states/work items through the
  real Plane REST API and planned one create for a synthetic validated finding.
- `--apply` created one work item; a second `--apply` updated the same work item
  (`created=0, updated=1`) with the same `external_id`, proving idempotency.
- The probe work item was deleted through the Plane API afterwards (HTTP 204).
- Only synthetic report data was used. The API token is stored only in the
  local gitignored `.env` and was not committed.

## Live `gh` check

- Authenticated `gh` account: `sameerbandaru`, scopes `gist`, `read:org`,
  `repo`, `workflow`.
- Read-only `pr_intelligence.py --gh-pr 1 --repo cli/cli` fetched PR metadata
  and changed files (`command/pr.go`) with zero model calls.
- `gh_publish.py ... --pr 1 --repo cli/cli --comment --check-run --dry-run`
  rendered the PASS comment and Check Run payload without writing to GitHub.

## Anchor Browser provider (unit verification)

- `python -m pytest services/agent/tests/test_anchor_engine.py -q` — **7 passed**.
- Covered: REST session create/end request shape and header, nested/top-level
  response shapes, 404 cleanup tolerance, config validation, isolated sessions
  per context, idempotent close, cleanup when CDP connection fails, provider
  selection, and no API-key leakage in errors.
- Live Anchor verification with the local gitignored key: created a session
  over `POST /v1/sessions`, connected `AnchorBrowserEngine` over CDP, navigated
  to `https://example.com/`, observed title `Example Domain`, closed the
  context, and ended the session with `DELETE /v1/sessions/{id}`. No key or CDP
  URL was printed or committed. Local Playwright/CDP remains the default
  provider unless `BROWSER_PROVIDER=anchor` is set.

## Limits

- GitHub writes (comment, Check Run, commit status) are covered by mocked
  unit tests and dry-run rendering; no write was performed on a real PR during
  this check.
- Real-time GitHub webhooks and per-Sentinel-project Plane mappings remain
  future work; see `docs/integrations.md`.
