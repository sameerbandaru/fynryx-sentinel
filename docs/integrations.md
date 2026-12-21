# Plane and GitHub integrations

Sentinel's release decision remains deterministic and independent of any tracker or
code host. These integrations publish the result of that decision; they never
change which findings are release-eligible.

## Plane (self-hosted)

Validated blockers become Plane work items. Unreviewed, model-invented, partial,
or untrustworthy results are **never** sent to Plane.

### Configuration

Set these in the API/worker environment (or export them before running the CLI):

```bash
PLANE_BASE_URL=https://jira.fynryx.com
PLANE_WORKSPACE_SLUG=fynryx
PLANE_PROJECT_ID=<plane-project-uuid>
PLANE_API_KEY=<plane-api-token>
# Optional overrides; otherwise Sentinel resolves by state group:
# PLANE_STATE_OPEN_ID=<todo-state-uuid>
# PLANE_STATE_DONE_ID=<done-state-uuid>
SENTINEL_PUBLIC_URL=https://sentinel.fynryx.com
```

`GET /settings` reports `integrations.plane.configured`, base URL, workspace and
project id, and whether an API key is present. The key itself is never returned.

### API workflow

All routes require an authenticated session and project RBAC; writes require
`author`, `approver`, or `admin`.

- `POST /runs/{run_id}/integrations/plane/sync` — sync validated findings from
  the run. Pass `{"comparison_id": "<comparison-uuid>"}` to sync a versioned
  comparison's blocking cases instead.
- `POST /findings/{finding_id}/integrations/plane/resolve` — move the linked
  work item to the Plane `completed` state after a fix is verified.
- `GET /projects/{project_id}/integrations/plane/links` — list provider links
  for the project (any project member).

Every sync writes an audit event (`plane.sync.completed` or
`plane.finding.resolved`). Links are stored in `integration_links` (migration
`0006`) with a unique `(project_id, provider, internal_type, internal_id)`
constraint. Each Plane work item also carries `external_source="sentinel"` and a
deterministic `external_id` (`finding:<id>` or
`comparison:<comparison-id>:<case-id>`), so re-syncs update the same item and do
not create duplicates even if the local link table is lost.

Existing work items keep their human workflow state on re-sync; only new items
are placed in the open state. Use the resolve endpoint to close an item.

### CLI workflow

Useful in CI or local release operations. Dry-run is the default:

```bash
python scripts/plane_sync.py report.json
python scripts/plane_sync.py report.json --apply
python scripts/plane_sync.py report.json --comparison comparison.json --apply
python scripts/plane_sync.py --comparison comparison.json --comparison-id <id> --apply
```

The CLI refuses untrustworthy comparisons, prints the planned/created/updated
items as JSON, and exits `2` on configuration or Plane API errors.

### Verified live check

Against `https://jira.fynryx.com` (workspace `fynryx`, project `Livraah`), a
synthetic validated-blocker report was dry-run, created, re-run (updated the
same work item, no duplicate), and the probe work item was deleted. No real
customer data was included.

## GitHub through the authenticated `gh` CLI

This is a CLI/CI bridge, not a GitHub App. It uses the existing `gh` login
(scopes `repo` is enough for PR reads/comments/statuses; a Check Run write also
needs checks permission, which GitHub Actions' `GITHUB_TOKEN` gets with
`checks: write`).

### PR change-to-journey selection

Read-only by default:

```bash
python scripts/pr_intelligence.py \
  --registry reviewed-journeys.json \
  --gh-pr 123
```

Optional writes through `gh` (explicit flags):

```bash
python scripts/pr_intelligence.py \
  --registry reviewed-journeys.json \
  --gh-pr https://github.com/acme/app/pull/123 \
  --post-comment \
  --status success
```

- `--post-comment` upserts one PR comment identified by
  `<!-- sentinel:pr-intelligence -->` (PATCH if it exists, POST otherwise).
- `--status success|failure|pending|error` posts a commit status on the PR head
  with context `sentinel/pr-intelligence`.

The selection still uses zero model calls and never merges or pushes code.

### Release-gate publishing

```bash
python scripts/gh_publish.py report.json \
  --comparison comparison.json \
  --pr 123 \
  --comment --check-run
```

`gh_publish.py` evaluates the same deterministic gate as
`scripts/gate_report.py` (`0` pass, `1` validated blocker, `2` no trustworthy
decision) and can:

- upsert a PR comment marked `<!-- sentinel:gate -->`;
- create a `Sentinel Release Gate` Check Run with `success`/`failure` and
  annotations for blockers that carry a safe repo-relative `path`/`file` and
  optional `line`;
- post a commit status with context `sentinel/release-gate`.

Use `--dry-run` to render the comment/check payload without writing. Unsafe
annotation paths (absolute, `..`, URLs, backslashes) are dropped. After a
successful publish (or dry-run) `gh_publish.py` exits `0`; the gate decision is
in the JSON `exit_code` and in the posted comment/check. Keep
`scripts/gate_report.py` as the merge-blocking step.

### GitHub Actions example

```yaml
permissions:
  contents: read
  pull-requests: write
  checks: write
  statuses: write

steps:
  - uses: actions/checkout@v4
  - run: python scripts/gate_report.py report.json --comparison comparison.json
  - if: always()
    run: |
      python scripts/gh_publish.py report.json --comparison comparison.json \
        --pr "${{ github.event.pull_request.number }}" \
        --comment --check-run
    env:
      GH_TOKEN: ${{ github.token }}
```

The `if: always()` step publishes the failing result even when the gate exits
`1` or `2`; the gate step remains the merge-blocking signal.

## Anchor Browser (optional cloud browser provider)

Sentinel's browser layer supports an optional Anchor Browser provider for
isolated cloud Chromium sessions. Anchor is the **execution infrastructure**;
Sentinel's policy gate, verifier, evidence, and release gate stay the same.

Enable it explicitly (local Playwright/CDP remains the default):

```bash
BROWSER_PROVIDER=anchor
ANCHORBROWSER_API_KEY=...
# optional:
ANCHOR_API_BASE_URL=https://api.anchorbrowser.io
ANCHOR_SESSION_CONFIG_JSON={}
```

Behavior:

- `open_context(policy)` creates one Anchor session via `POST /v1/sessions`,
  connects Playwright over its `cdp_url`, and wraps the page in the same
  `PlaywrightContext` used by local runs.
- Each context is an isolated session; multiple contexts can run concurrently.
- `close()` closes the CDP connection and calls `DELETE /v1/sessions/{id}` even
  if connection setup fails. Anchor bills a session until it ends.
- The API key and CDP URL are never logged or included in errors.
- Free-plan sessions work with an empty `ANCHOR_SESSION_CONFIG_JSON`; proxy,
  managed authentication, captcha solving, and stealth need higher Anchor
  plans.

Security note: Anchor is a third-party cloud browser. Do **not** send private
Livraah previews, production customer data, or real credentials to it without
explicit approval. Use dedicated test accounts and a non-production test
environment; request Zero Data Retention if required.

## Not yet implemented

- Real-time GitHub webhook receiver / GitHub App installation flow. `gh` covers
  on-demand and CI execution; a webhook service is the next step for
  event-driven runs without a workflow.
- Per-Sentinel-project Plane project mapping. Current Plane configuration is
  process-level (`PLANE_PROJECT_ID`); use separate API deployments or extend the
  link/config table for multi-project SaaS.
- Automatic resolution of Plane items when a monitored check later passes.
  Resolution is currently explicit through the resolve endpoint.
