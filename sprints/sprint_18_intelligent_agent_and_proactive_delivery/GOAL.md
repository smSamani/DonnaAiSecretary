# Sprint 18 — Intelligent Agent & Proactive Delivery

Date opened: 2026-07-09

## One-Paragraph Goal

Turn Donna from a one-shot classify-then-branch router into a real, safe, **bounded tool-calling AI secretary** that (1) tracks job applications by extracting structured data from job descriptions, (2) updates the correct existing case when the user reports a follow-up email/call — finding the company on its own, (3) creates reminders — including auto-suggested follow-up reminders inferred from content — and **proactively messages the user on the due date with a useful summary**, (4) sets manual reminders on request, (5) asks for approval with scenario-appropriate buttons before any write, (6) makes natural conversation, (7) is built on LangChain + LangGraph, (8) can stream, and (9) can close or delete a case or reminder on request. Everything must stay safe: allowlisted tools, human approval before writes, idempotency, one poller, no secrets.

## Why This Sprint Exists (evidence from the current code)

An audit on 2026-07-09 found:

- **Data layer is ~80% built and good.** `SaveApplicationNoteTool` already creates/updates `Job`, `Contact`, `JobEvent`, `RawInput`, semantic `JobChunk`, all idempotent. `Job` has rich fields (status, location, work_mode, next_action, next_action_at, contact_*, strengths, gaps). `Reminder` has a `job_id` FK. `JobAlias` and pgvector `JobChunk(embedding Vector(768))` exist.
- **The intelligence feeding it is missing or stubbed.** `app/ai/extraction.py` is a 32-line dataclass with **no LLM**. DonnaGraph's `_execute_save_note` feeds only `company + note text` plus a hardcoded `role="Analyst" if "analyst" in note` hack. So rich fields are never populated.
- **No proactive delivery.** `ReminderRepository.list_pending(up_to)` exists but is **called nowhere**. There is **no scheduler/worker**. The bot is polling-only and purely reactive — it physically cannot message the user on a future date.
- **No smart case resolution.** `ContextResolver` only uses explicit/reply/active company; there is no alias/semantic matching to find which saved application a follow-up belongs to. In DonnaGraph `active_context` is set to `{}`.
- **The core is a one-shot router.** One message → one action → done. It cannot chain extract→save→remind, or read→update, in one turn. This is the architectural blocker for features 1–3.
- **No delete/close.** No planner action, tool, or button for closing/deleting a case. Reminder has soft `cancel` only.
- **No streaming.** No `astream` anywhere.
- **Working already (this file's baseline):** manual reminders, approval Confirm/Cancel buttons, casual conversation with memory (wired in Sprint 17.5), read_memory (basic), list_inventory, LangGraph StateGraph core with durable Postgres checkpointer.

## Target Architecture

Governed by `docs/ARCHITECTURE_LOCK.md` v2 (updated 2026-07-09). Read it first. In short:

- DonnaGraph becomes a **bounded tool-calling agent**: one LLM sees conversation history + active case + memory snapshot, and emits structured tool calls in a loop capped at `DONNA_MAX_AGENT_ITERATIONS` (default 4). Approval interrupts gate all writes. The LLM never writes the DB directly.
- New allowlisted tools: `update_case` (log follow-up event + update job fields), `close_case`, `delete_case`, plus the existing ones. A real `extract_application_fields` step.
- A new **Proactive Delivery Worker** sends due reminders with summaries and marks them delivered.
- Optional **streaming** via progressive Telegram message edits.

## Scope (in)

- Structured application extraction via LLM.
- Smart case resolution (explicit → reply → active → alias → semantic → LLM disambiguation).
- New tools: update_case, close_case, delete_case; delete/soft-delete reminder.
- Bounded tool-calling agent core (behind a flag), replacing the one-shot router path.
- Auto-reminder suggestion from extracted content (approval-gated).
- Proactive reminder delivery worker.
- Scenario-based approval buttons for all sensitive writes.
- Streaming (optional, flagged).
- Full test coverage, server validation, flagged rollout, rollback.

## Scope (out)

- No new chat platforms (Telegram only).
- No voice/documents/calendar/email-sending (future).
- No second Telegram poller.
- No deleting the user's existing PostgreSQL data during development.
- No secrets in logs/commits.

## Completion Criteria (Sprint 18 is done when)

All acceptance criteria across TASK_001..TASK_009 pass, plus these end-to-end live behaviors verified from an allowed Telegram test account:

1. Paste a job description → Donna extracts company, role, location, work mode, key requirements, and a fit summary, asks approval, and on approval saves a structured `Job` + `JobEvent`.
2. Later say "I emailed Steel Door to follow up" (or even without naming it, when it is the active/most-likely case) → Donna finds the right case, logs a `follow_up_email` `JobEvent`, updates `last_contacted_at`, confirms naturally.
3. If input implies "call back next week", Donna proposes a reminder linked to that job with a Confirm button; on Confirm a `Reminder` with `job_id` is created.
4. On the due date/time, Donna **proactively messages** the user with the reminder task + a short case summary, exactly once.
5. "Remind me tomorrow at 10 to update my CV" → manual reminder created (no job link).
6. "This Steel Door thing is over, close it" → approval button → `Job.status = closed`. "Delete that reminder" → reminder removed/cancelled.
7. Casual conversation stays natural and remembers the thread.
8. Streaming (if enabled) shows progressive output without breaking delivery.
9. `scripts/run_all_debug_checks.py` and `scripts/secret_scan.py` pass locally and on server; the agent is flag-guarded and reversible.

## Mandatory Documentation Gate

Before implementing ANY task, the executing model MUST read the official docs listed in `REFERENCES.md` for that task's area and record (in the task file or HANDOFF.md) the URLs reviewed, date, and key API facts it will use. Do not code framework behavior from memory — LangChain/LangGraph APIs change.

## Safety Rules (apply to every task)

- Do not print secrets or `.env`.
- Do not start a second Telegram poller.
- Do not delete the user's real PostgreSQL data.
- Every write tool is idempotent + audited.
- Sensitive/destructive writes require approval.
- Keep the agent loop bounded.
- Keep `USE_DONNA_GRAPH` / new flags reversible; document rollback per task.

## Recommended Execution Order

TASK_001 (scheduler) → TASK_002 (extraction) → TASK_003 (new tools) → TASK_004 (case resolver) → TASK_005 (tool-calling agent core) → TASK_006 (auto-reminder suggestion) → TASK_007 (streaming) → TASK_008 (approval/HITL generalization) → TASK_009 (integration, tests, rollout).

TASK_001–004 deliver value and are low-risk building blocks. TASK_005 is the architectural centerpiece and consumes 002–004. TASK_006–008 ride on 005. TASK_009 ships it.
