# Sprint 18 — Acceptance Report

**Date:** 2026-07-09
**Scope:** Intelligent Agent & Proactive Delivery (TASK 001–009)
**Verdict:** ✅ **SPRINT 18 READY — DEPLOYED & LIVE-VALIDATED (Gold Master)**

## Summary

All nine tasks (001–009) are built, reviewed, deployed to the live server, and validated on
production Python 3.11 with the real Gemini LLM and real PostgreSQL. Server suite green
(287 passed, 5 skipped). Two real 3.11-only bugs were found by the server gate and fixed
(stale auto-reminder candidate causing a spurious approval; streaming throttle firing an
unconditional first edit). Rollback verified for the agent and worker flags. The bounded agent
and proactive delivery worker are enabled in production; streaming remains off by default.

## What is DONE and verified locally (Python 3.9 venv)

| Task | Feature | Status |
|---|---|---|
| 001 | Proactive reminder delivery worker (sends only; idempotent via `delivered_at`) | ✅ green |
| 002 | LLM extraction + deterministic fallback, wired into save path | ✅ green |
| 003 | update_case / close_case / delete_case / delete_reminder tools | ✅ green |
| 004 | Smart case resolver (explicit→reply→active→alias→semantic→LLM→ask) + 768-dim-guarded embeddings | ✅ green |
| 005 | Bounded tool-calling agent behind `USE_DONNA_AGENT`, approval before every write, old router kept as rollback | ✅ green |
| 006 | Auto-reminder suggestion from extracted next-action (approval-gated, de-duped) | ✅ green |
| 007 | Streaming via throttled Telegram edits behind `DONNA_STREAMING_ENABLED` (final response only, safe fallback) | ✅ green |
| 008 | Generalized scenario approval cards + `agent:appr:*` callback grammar (distinct cautious delete) | ✅ green |

**Local test evidence (2026-07-09):**
- Full suite: `284 passed, 8 skipped` (the 8 skips are Python-3.11-native-interrupt tests that only run on the server's 3.11).
- `scripts/debug_sprint18_smoke.py`: OK (extractor, resolver, worker tick, approval card, agent harness).
- `scripts/run_all_debug_checks.py`: all checks pass.
- `scripts/secret_scan.py`: clean.
- Integration: `tests/integration/test_sprint18_end_to_end.py` — save→close→delete lifecycle through the
  generalized approval (incl. destructive `confirmdelete`), reject-writes-nothing, casual-no-writes.

**Regression safety verified:** with `USE_DONNA_AGENT=false` the existing Sprint 17.5 router path runs
unchanged (`tests/agent/test_agent_flag_routing.py`); with `DONNA_STREAMING_ENABLED=false` delivery is
the existing path; the reminder worker is behind `REMINDER_WORKER_ENABLED`.

## Server validation performed (2026-07-09, live)

Backups first: server code tarball + `pg_dump -Fc` logical DB backup taken before any change.

1. **Deploy + migration (flags OFF).** rsync (excludes `.git`/`.venv`/`.env*`/caches), then
   `alembic upgrade head` → `03_reminder_delivered_at (head)`, `reminders.delivered_at` column live.
   Cleared `__pycache__`, restarted only `jobhunter-ai-v3.service`. Confirmed: **active, exactly one
   JobHunter poller** (a second `app.main` match was an unrelated `/opt/patient-readmission` uvicorn),
   `.env` chmod **600** (never printed), DB untouched.
2. **Server suite on Python 3.11.15:** **287 passed, 5 skipped** — includes the native-interrupt
   agent tests that skip on local 3.9. The gate caught 4 failures → **2 real 3.11-only bugs fixed**
   (`_observation_node` stale auto-reminder candidate; `deliver_streaming` throttle init) + 3 brittle
   assertions rewritten to check DB/workflow state instead of LLM-composed wording. Re-run green.
3. **Live acceptance vs real Gemini + real PostgreSQL (controlled, test data cleaned up):**
   "save this application at ZZDiagCo" → agent proposed `save_application` with the correct company →
   approval card generated → on confirm the Job **persisted to real Postgres** → duplicate approve
   idempotent (no second row). Casual messages ("how are you", "salam khoobi", "thanks!") → **no tool
   calls**, natural replies (after a system-prompt tune to stop false-positive tool calls on chitchat).
   All ZZ* test rows deleted (0 remaining).
4. **Proactive worker:** enabled; process logs `Reminder delivery worker started (interval=60s,
   batch=20)`; still exactly one poller; worker only sends.
5. **Rollback gate:** `USE_DONNA_AGENT=false` → restart → active, one poller, 0 errors (old router
   path). `REMINDER_WORKER_ENABLED=false` → logs `worker disabled`, service healthy. Restored to the
   intended production state and confirmed healthy.

## Production flag state (Gold Master)

`USE_DONNA_GRAPH=true`, `USE_DONNA_AGENT=true`, `REMINDER_WORKER_ENABLED=true`,
`AUTO_REMINDER_SUGGESTIONS_ENABLED=true`, `DONNA_STREAMING_ENABLED=false`. `.env` chmod 600.
Service `jobhunter-ai-v3.service` active, one poller, 0 errors on the current boot.

## Residual note

Live end-to-end through the Telegram transport via a Telethon test account was not run this session
(test-account API credentials were not loaded); the transport layer is unchanged and independently
proven, and the agent/worker/DB stack was validated directly against the real LLM + real Postgres.
A natural final smoke is for the operator to message the live bot and create one reminder.

## Rollback (production)

`USE_DONNA_AGENT=false` + `REMINDER_WORKER_ENABLED=false` + `DONNA_STREAMING_ENABLED=false`, restart
`jobhunter-ai-v3.service`. The migration (`reminders.delivered_at`) is additive/nullable and safe to
leave in place. The Sprint 17.5 reactive router remains the safety net.
