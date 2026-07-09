# Sprint 18 Status

**Sprint:** Sprint 18 — Intelligent Agent & Proactive Delivery
**Opened:** 2026-07-09
**Current Task:** TASK 001 + 002 DONE (this track); 003 + 004 handed to Codex (parallel)
**Overall status:** IN PROGRESS — 001 + 002 implemented and green locally (Python 3.9); 003 + 004 handed to a parallel Codex track against a frozen interface.

## Parallel Execution Split (2026-07-09)

To let TASK 003/004 run on Codex in parallel without merge conflicts, ONE owner (this track)
holds the entire shared spine; Codex builds only new leaf files.

- **This track owns:** `app/db/models.py`, `app/db/repositories.py`, `app/config.py`,
  `app/main.py`, migrations, `app/tools/save_application_note.py`, plus TASK 001 + 002.
- **Codex owns (leaf files only):** `app/tools/update_case.py`, `app/tools/close_case.py`,
  the `delete` variant in `app/tools/reminder_actions.py`, `app/ai/case_resolver.py`,
  `app/ai/embeddings.py`, and their tests. Codex touches NO shared file.
- The frozen interface Codex codes against is in `CODEX_PROMPT_TASK_003_004.md` and is
  already implemented here (see "Repository interface added" below).

## Task Board

| Task | Title | Status |
|---|---|---|
| 001 | Proactive Reminder Delivery Worker | DONE (this track) |
| 002 | Structured Application Extraction (LLM) | DONE (this track) |
| 003 | update_case / close_case / delete_case / delete_reminder tools | DONE (Codex; reviewed + verified) |
| 004 | Smart Case Resolution | DONE (Codex; reviewed + verified) |
| 005 | Bounded Tool-Calling Agent Core | DONE (Codex; reviewed + verified) — behind USE_DONNA_AGENT; see TASK_005_HANDBACK.md |
| 006 | Auto-Reminder Suggestion from Content | DONE (Codex; reviewed + verified) — behind auto_reminder_suggestions_enabled |
| 007 | Streaming Responses | DONE (Codex; reviewed + verified) — behind DONNA_STREAMING_ENABLED; see TASK_006_007_HANDBACK.md |
| 008 | Approval / HITL Generalization | DONE (self) — scenario cards + agent:appr:* callbacks; cautious delete |
| 009 | Integration, Tests, Live Validation, Rollout | DONE (self) — DEPLOYED & LIVE-VALIDATED; server 287 passed on 3.11; agent+worker enabled; rollback verified. SPRINT 18 READY. |

## Done Before This Sprint (baseline — do not re-do)

- Sprint 17: DonnaGraph launch-readiness; `USE_DONNA_GRAPH=true` live on server (Python 3.11.15).
- Sprint 17.5 (this working session, 2026-07-08/09): fixed that the LLM planner + conversational LLM were never wired into the live DonnaGraph; fixed 4 live-only production bugs (sync-vs-async `AsyncPostgresSaver` call, dict-vs-`ButtonSpec` buttons, duplicate `pending_clarifications` rows, `:`-in-thread-id callback truncation); wired conversation memory (`conversation_timeline`) into the LLM; stopped the deterministic router from hijacking chat into empty tool paths. Result: Donna now converses naturally with memory. Details in `docs/DONNA_LANGGRAPH_ROLLOUT_READINESS.md` and the Sprint 17 TASK_008 report.

## Current Known Risks / Open Items Carried In

- Planner context bias when a stale pending reminder exists (pre-existing, both paths) — TASK_005's agent should supersede this.
- 11 pre-existing unrelated test failures in `tests/presentation` / `tests/integration` (button/card API drift) — decide fix-vs-out-of-scope during TASK_009.
- English reminder time-parser bug (dateparser) — separate; may surface in TASK_002's date handling; note if hit.
- `EMBEDDING_MODEL` must output 768 dims to match `JobChunk.embedding` (TASK_004).

## Repository interface added (frozen — Codex depends on it)

In `app/db/repositories.py` (this track):
- `JobRepository.get_job(job_id)`, `close_job(job_id, status="closed")`,
  `delete_job(job_id) -> bool` (deletes Contact/JobEvent/JobChunk/JobAlias children;
  NULLs job_id on Reminder + ConversationTimeline; returns False if job absent).
- `ReminderRepository.list_due(now, limit=20)`, `mark_delivered(reminder_id, delivered_at)`,
  `delete_reminder(reminder_id) -> bool` (safe no-op if absent).
- New `JobAliasRepository`: `create_alias(job_id, alias)` (normalized, idempotent),
  `find_jobs_by_alias(alias) -> Sequence[Job]`, `list_for_job(job_id)`.
- `SemanticChunkRepository.search(embedding, limit)`: now a dialect-gated pgvector
  cosine-distance query (PostgreSQL only; returns [] on SQLite / no-embedding, so tests
  and resolver degrade gracefully).

Schema/config: `Reminder.delivered_at` column + migration `03_reminder_delivered_at`
(down_revision `71e708984e4f`). Config flags added (all owners): `REMINDER_WORKER_ENABLED`,
`REMINDER_WORKER_INTERVAL_SECONDS`, `REMINDER_WORKER_BATCH_SIZE`, plus reserved
`USE_DONNA_AGENT`, `DONNA_MAX_AGENT_ITERATIONS`, `AUTO_REMINDER_SUGGESTIONS_ENABLED`,
`DONNA_STREAMING_ENABLED`.

## Files delivered this track

- TASK 001: `app/workers/reminder_delivery.py`, `app/presentation/reminder_summary_cards.py`,
  `app/workers/__init__.py`, worker wiring in `app/main.py`, `CreateReminderTool` now stores
  `{user_id, chat_id}` in reminder metadata for chat resolution,
  `tests/workers/test_reminder_delivery.py` (6 tests).
- TASK 002: `app/ai/extraction.py` rewritten (Pydantic v2 `ApplicationExtraction` +
  `ApplicationExtractor` LLM/deterministic service), wired into `DonnaGraphTestHarness`
  (`extractor`/`config` params) and `_execute_save_note`, threaded via `JobHunterAgent`,
  `tests/ai/test_extraction.py`, `tests/graphs/test_save_note_extraction_wiring.py`.

## Latest Validation

- 2026-07-09 (local, Python 3.9): full suite `258 passed, 7 skipped`; `scripts/secret_scan.py`
  clean; `scripts/run_all_debug_checks.py` all OK. Not yet deployed/validated on server.
- Baseline server state (2026-07-09): `jobhunter-ai-v3.service` active, one poller,
  `USE_DONNA_GRAPH=true`, `.env` 600, PostgreSQL untouched.

## Next Step

Merge Codex's TASK 003 + 004 leaf files, then TASK 005 (bounded tool-calling agent) binds the
extractor, resolver, and new tools. Server deploy of 001/002 gated on TASK 009 rollout (run
`alembic upgrade head` for `delivered_at`; worker defaults ON but is flag-reversible).
