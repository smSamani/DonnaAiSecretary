# TASK 009 — Integration, Tests, Live Validation, Flagged Rollout, Rollback

## Objective

Prove the whole Sprint 18 system works end-to-end, deploy it safely to the server behind flags, run controlled live acceptance from an allowed Telegram test account (Telethon), and document rollback. Only after this passes is Sprint 18 "done".

## Depends On

- TASK_001..TASK_008 complete.

## Read First (mandatory)

- `docs/PRODUCTION_RUNBOOK.md`, `docs/RUNTIME_CONFIGURATION.md`.
- Sprint 17's TASK_008 live-acceptance approach (Telethon test accounts; never the bot token impersonating a user; session files chmod 600, never committed; secret-filtered diagnostics).
- The server facts in `HANDOFF.md`.

## Allowed Files

```text
tests/integration/test_sprint18_end_to_end.py   (new)
scripts/run_all_debug_checks.py                 (add sprint-18 checks)
docs/SPRINT18_ACCEPTANCE_REPORT.md              (new)
docs/RUNTIME_CONFIGURATION.md, docs/PRODUCTION_RUNBOOK.md, docs/LIVE_BETA_DEPLOYMENT_REPORT.md (update)
sprints/sprint_18_.../STATUS.md, HANDOFF.md
```

## Forbidden Files / Actions

Do not:
- Enable any Sprint 18 flag in production before local + server validation passes.
- Start a second poller; print secrets; delete real data.
- Claim "done" if any acceptance gate fails.

## Requirements (step by step)

### 1. Local end-to-end suite

`tests/integration/test_sprint18_end_to_end.py` (file-backed DB, scripted/stubbed LLMs) covering the full flows:
- JD → extract → approve → structured Job saved.
- Follow-up → resolve case → approve → JobEvent + field update.
- Implied follow-up → proposed reminder (job-linked) → approve → reminder created.
- Delivery worker tick → due reminder delivered once with summary → marked delivered.
- Manual reminder → created → delivered.
- Close case → approve → status=closed. Delete case → cautious approve → removed. Delete reminder → removed.
- Casual conversation → natural, memory-aware, no tool calls.
- Bounded loop cap enforced; no write without approval; no internal leaks; idempotency on duplicate approvals.

### 2. Debug checks + secret scan

- Extend `scripts/run_all_debug_checks.py` with Sprint 18 smoke checks (extractor deterministic path, case resolver no-network path, worker tick against a temp DB, agent flag routing).
- `scripts/secret_scan.py` must pass.

### 3. Server validation (flags OFF first)

- Deploy code with `USE_DONNA_AGENT=false`, `REMINDER_WORKER_ENABLED` per plan, `DONNA_STREAMING_ENABLED=false`. Preserve `.env` (chmod 600, never print) and `.venv`. Run migrations (`alembic upgrade head` — includes `reminders.delivered_at`).
- Run the full server suite + debug checks + secret scan with flags off. Confirm service active, one poller, no old V1/V2, `.env` 600.

### 4. Controlled live acceptance (flags ON, allowed test account)

- Turn on the delivery worker; verify a near-future reminder is delivered proactively, exactly once, with summary.
- Turn on `USE_DONNA_AGENT=true`; via Telethon (test account, not personal; not the bot token as a user) run the Completion-Criteria scenarios from `GOAL.md`. Capture sanitized results into `docs/SPRINT18_ACCEPTANCE_REPORT.md`.
- Verify: approvals gate writes; case resolution picks the right job; proactive delivery fires; close/delete work; conversation stays natural; no secret/internal leaks in logs.

### 5. Rollback gate (must verify, like Sprint 17)

- Flip `USE_DONNA_AGENT=false` → restart → confirm the old router path answers safely and one poller runs. Flip `REMINDER_WORKER_ENABLED=false` → restart → confirm no proactive sends. Then restore the intended production flag state. Document every rollback command.

## Acceptance Criteria

- All local integration tests pass on Python 3.11 (and the 3.9 compat path where applicable).
- Server suite + debug checks + secret scan pass with flags off AND on.
- Every Completion Criterion in `GOAL.md` is demonstrated live and recorded (sanitized) in `docs/SPRINT18_ACCEPTANCE_REPORT.md`.
- Rollback verified for both flags.
- Final verdict recorded: `SPRINT 18 READY` / `BLOCKED` with evidence. No launch-ready claim unless the gate actually passes.

## Tests Required

- `tests/integration/test_sprint18_end_to_end.py` (above).
- Green full suite locally + on server.

## Rollback

`USE_DONNA_AGENT=false` + `REMINDER_WORKER_ENABLED=false` + `DONNA_STREAMING_ENABLED=false`, restart `jobhunter-ai-v3.service`. The Sprint 17.5 router path + reactive-only behavior is the safety net.

## Handoff Update Required

Final STATUS.md/HANDOFF.md; write `docs/SPRINT18_ACCEPTANCE_REPORT.md`; update `sprints/CURRENT_TASK.md` and `sprints/CURRENT_SPRINT.md`.

## Prompt To Use

```text
Read all control files, GOAL.md, every TASK_001..008, and this task. Do controlled, flag-guarded
integration + live acceptance from an allowed Telethon test account (never the bot token as a user;
session files chmod 600, never committed; sanitize all diagnostics). Verify rollback for both flags.
Do not enable flags in production until local + server validation passes. Do not claim done unless the
gate passes. Write the acceptance report. Update STATUS, HANDOFF, CURRENT_TASK, CURRENT_SPRINT.
```
