# Fynryx Sentinel — Submission & Demo Guide

## Short description (≤ 180 characters)

> Autonomous QA agent that finds real web defects, proves them with 2x deterministic replay, and exports evidence-backed reports and Playwright regression tests.

## One-line pitch

**AI agents find bugs. Sentinel proves them.**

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
(Explorer and Functional roles) and verifier-adjacent live runs. We configured
`INFERENCE_BASE_URL`, `INFERENCE_API_KEY`, and `MODEL_EXPLORE` / `MODEL_FUNCTIONAL` /
`MODEL_VERIFY` to use `deepseek/deepseek-v4.1-flash-eco`, and used Nexus during the final build
phase for live end-to-end discovery runs, prompt/tool-schema iteration, and agent reliability
testing. Token usage and the model name are visible in Nexus Analytics/Savings screenshots.

## Demo video outline (4 minutes, own voice)

Aim for 3:45–4:15. Show a genuine run; do not use hardcoded findings or fabricated metrics.

1. **0:00–0:20 — Hook**
   "AI coding agents can write tests, but how do you trust an AI QA agent's bug report? Sentinel
   doesn't just find defects — it proves them with deterministic replay and turns them into
   regression tests."
2. **0:20–0:45 — What it is**
   Show the app: runs dashboard, new run form (target URL, objective, mode, budget), and the
   authorized demo target. Explain: "Point Sentinel at an authorized web app and give it an
   objective. Agents explore and test it in a real browser."
3. **0:45–1:45 — Live autonomous discovery**
   Create a run against `http://demo-booking/search` with the checkout objective. Show live
   progress: agents, journeys, findings appearing. Mention the demo app has 15 planted defects
   across functional, console/network, and validation/UX categories, and a clean control mode.
4. **1:45–2:30 — Independent verification**
   Open the finding detail. Show:
   - expected vs actual behavior and the observable assertion;
   - two verification attempts (`REPRODUCED` / `REPRODUCED`);
   - evidence completeness, release eligibility, and the trust banner.
   Explain: "The verifier replays the recorded trace twice in fresh browser contexts and
   evaluates a deterministic assertion. No LLM decides whether the bug is real."
5. **2:30–3:15 — Proof-carrying evidence**
   Show the screenshot, reproduction steps, trace/action log, SHA-256 hashes, and report
   exports (JSON/Markdown/SARIF). Download the generated Playwright regression test and show
   that it asserts the expected behavior (it fails on the defective build, passes after a fix).
6. **3:15–3:45 — Product & engineering depth**
   Briefly show targets/settings and mention security/reliability: SSRF + network policy,
   prompt-injection framing, redaction, fenced leases, crash recovery, atomic budgets, Docker
   isolation. Mention `scripts/gate_report.py` for CI release gating.
7. **3:45–4:00 — Close**
   "Sentinel is a trust layer for autonomous testing: discovery by AI, proof by deterministic
   replay, output your CI can consume. Built with Fireworks Nexus."

## Required submission checklist

- [ ] Public GitHub repository (verify no secrets in history; `.env` is gitignored)
- [ ] Project name + ≤180-character description
- [ ] Live project URL (optional; if unavailable, public repo + demo video are required)
- [ ] 4-minute demo video with own voice (no AI voiceover)
- [ ] Technologies used
- [ ] Nexus account ID + Analytics/Savings screenshots (hide API keys/emails/billing)
- [ ] Nexus usage explanation
- [ ] LinkedIn / X / Discord profiles
- [ ] Submit before **Sunday, Dec 20, 8:59 PM PST / Monday, Dec 21, 04:59 UTC**

## Recording tips

- Use the local demo stack or full Compose stack; keep the browser at 1440×900 for crisp text.
- Do not cut away failed/inconclusive results; explain them honestly if they happen.
- Show real timing and real cost/budget numbers from the run.
- Mention the model/provider (Fireworks Nexus) explicitly when showing live agent activity.
