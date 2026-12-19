# Fynryx Sentinel — Submission & Demo Guide

## Short description (≤ 180 characters)

> For release engineers who distrust AI bug reports, Sentinel replays findings twice and exports a Playwright test to check the fix.

## One-line pitch

**AI discovers the defect. Sentinel proves the regression, verifies the fix, and leaves behind a permanent test.**

## Technologies used

- **Coding agent:** OpenCode
- **Inference:** Fireworks Nexus (OpenAI-compatible gateway), `deepseek/deepseek-v4.1-flash-eco`
- **Backend:** Python 3.12+, FastAPI, SQLAlchemy, PostgreSQL 16
- **Reliability:** Redis 7, transactional outbox, fenced leases, budget reservations
- **Browser:** Playwright, Chromium, token-gated CDP browser container
- **Storage:** MinIO / S3-compatible private object storage with signed URLs and SHA-256 hashes
- **Frontend:** Next.js 15, React 19, TypeScript, custom dark editorial design system
- **Infrastructure:** Docker Compose, Caddy
- **Testing:** pytest, Playwright Test, axe-core accessibility checks

## How we used Fireworks Nexus

Sentinel uses Nexus as the OpenAI-compatible inference backend for its autonomous browser agents
(Explorer and Functional roles) and live verification runs. We configured
`INFERENCE_BASE_URL`, `INFERENCE_API_KEY`, and `MODEL_EXPLORE` / `MODEL_FUNCTIONAL` /
`MODEL_VERIFY` to use `deepseek/deepseek-v4.1-flash-eco`, and used Nexus during the final build
phase for live end-to-end discovery runs, prompt/tool-schema iteration, and agent reliability
testing. Token usage and the model name are visible in Nexus Analytics/Savings screenshots.

## What makes this different

1. **AI expectations are validated independently.** A model-invented expectation (for example
   `999.00` when the approved rule says `240.00`) is rejected and cannot authorize a blocker.
2. **Deterministic 2x replay.** Two fresh browser contexts; measured values, expected values,
   reset status, and failure reasons are persisted per attempt.
3. **One unchanged Playwright test, two builds.** The generated test file is hashed, typechecked,
   and run against broken and fixed builds; only `baseURL` changes.
4. **Evidence integrity and CI decisions.** SHA-256 artifact hashes, readability checks, SARIF
   export, and a gate with explicit exit codes `0` (clean), `1` (validated blocker), `2` (no
   trustworthy decision).

## Measured local proof

- Generated test SHA-256: `745c92cab098d8d190607cff69426fba1ee13611c34850e92071738dcdc14135`.
- Defective demo-booking preview: `assertion_failed` on both attempts
  (expected `360.00`, received `120.00`).
- Clean reference preview: `passed` on both attempts.
- Decision: `REGRESSION` (see `docs/qualification/2026-12-20-build-comparison.md`).
- Verification soundness suite covers approved rules, rejected invented expectations,
  missing targets, unsupported assertion kinds, reset failures, corrupt evidence,
  trace validation, gate exit codes and redelivery.

## Demo video outline (4 minutes, own voice)

Aim for 3:45–4:15. Show genuine output; do not use hardcoded findings or fabricated metrics.

1. **0:00–0:20 — Show the symptom first**
   Two seats cost the same as one. Ask: how can a release engineer tell whether the app or the
   AI is wrong?
2. **0:20–0:55 — Objective + Nexus**
   Enter a real objective and start an authorized run. State the coding agent, registered Nexus
   option, and one build task performed through Nexus; separate this from the runtime model.
3. **0:55–1:35 — Autonomous discovery**
   Show live agent actions, observed price, and the separately reviewed price rule.
4. **1:35–2:15 — Verification + rejection of a false claim**
   Show two independent measured values. Present `999.00` as an intentionally wrong control and
   show exactly why it cannot block a release (expectation rejected, not release-eligible).
5. **2:15–3:10 — Same test on both builds**
   Download the generated Playwright test, show its SHA-256, run it against the broken build
   (assertion fails) and fixed build (passes unchanged).
6. **3:10–3:35 — Measured value and limits**
   Show measured developer effort/machine time, setup requirements, and one limitation. Include
   a historical Livraah example here only if executed and cleared for sharing.
7. **3:35–4:00 — Favorite Nexus feature + close**
   Say “My favorite feature about Fireworks Nexus is…” with a specific build experience. End on
   the test a developer keeps.

## Required submission checklist

- [ ] Public GitHub repository (verify no secrets in history; `.env` is gitignored)
- [ ] Project name + ≤180-character description
- [ ] Live project URL (optional; public repo + demo video are required)
- [ ] 4-minute demo video with own voice (no AI voiceover)
- [ ] Technologies used
- [ ] Nexus account ID + Analytics/Savings screenshots (hide API keys/emails/billing)
- [ ] Nexus usage explanation
- [ ] LinkedIn / X / Discord profiles
- [ ] Confirm eligibility with organizers if prior work exists before the build period
- [ ] Submit before **Monday, Dec 21, 10:29 AM IST / 04:59 UTC**

## Recording tips

- Use the local demo stack or full Compose stack; keep the browser at 1440×900 for crisp text.
- Do not cut away failed/inconclusive results; explain them honestly if they happen.
- Show real timing and real cost/budget numbers from the run.
- Mention the model/provider (Fireworks Nexus) explicitly when showing live agent activity.
