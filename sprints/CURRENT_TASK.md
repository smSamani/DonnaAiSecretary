# Current Task

**Sprint**: Sprint 18 — Intelligent Agent & Proactive Delivery

**Task**: Sprint 18 COMPLETE — 001–009 all DONE. Deployed & live-validated on the server (Python 3.11, real Gemini + Postgres); server suite 287 passed; agent + proactive worker enabled in production; rollback verified. **SPRINT 18 READY (Gold Master).** See `docs/SPRINT18_ACCEPTANCE_REPORT.md`. Optional next: operator Telegram smoke test; enable `DONNA_STREAMING_ENABLED` later if desired.

## Context

Sprint 17 is complete (DonnaGraph live on Python 3.11.15, `USE_DONNA_GRAPH=true`). A follow-on working session (2026-07-08/09) fixed that the LLM was never actually driving DonnaGraph, fixed 4 live-only production bugs, and wired conversation memory — Donna now converses naturally with memory.

Sprint 18 exists to make Donna a real intelligent job-application secretary. An audit of the code (recorded in `sprints/sprint_18_intelligent_agent_and_proactive_delivery/GOAL.md`) found the data layer is ~80% built but the intelligence and two architectural pieces are missing: a real extraction LLM, smart case resolution, a bounded tool-calling agent (replacing the one-shot router), and — most importantly — a proactive delivery worker (reminders are stored but never sent). `docs/ARCHITECTURE_LOCK.md` was upgraded to v2 to permit and govern this, keeping all safety guarantees.

## Start Here

Read, in order:
1. `docs/ARCHITECTURE_LOCK.md` (v2)
2. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/GOAL.md`
3. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/DECISIONS.md`
4. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/REFERENCES.md`
5. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/HANDOFF.md`
6. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/TASK_001_PROACTIVE_REMINDER_DELIVERY_WORKER.md`

## Recommended Task Order

001 (delivery worker) → 002 (extraction) → 003 (update/close/delete tools) → 004 (case resolver) → 005 (bounded tool-calling agent) → 006 (auto-reminder suggestion) → 007 (streaming) → 008 (approval/HITL) → 009 (integration, tests, flagged rollout, rollback).

## Safety

- No secrets, one poller, idempotent+approved writes, bounded agent loop, everything behind reversible flags. Do not delete real PostgreSQL data. See HANDOFF.md.
