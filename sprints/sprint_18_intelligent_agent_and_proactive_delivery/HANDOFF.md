# Sprint 18 Handoff (for the executing model — Codex or other)

This sprint is designed to be executed by a fresh model without chat history. Everything you need is in the repo files. Do not rely on any prior conversation.

## Mandatory Reading Order (before any coding)

1. `README_INDEX.md`
2. `00_START_HERE.md`
3. `docs/PROJECT_SOURCE_OF_TRUTH.md`
4. `docs/ARCHITECTURE_LOCK.md`  ← **v2, updated 2026-07-09. This is the governing design.**
5. `docs/MODEL_INDEPENDENCE_PROTOCOL.md`
6. `docs/TECH_STACK_LOCK.md`
7. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/GOAL.md`
8. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/DECISIONS.md`
9. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/REFERENCES.md`  ← **read the official docs for your task's area before coding**
10. This `HANDOFF.md`
11. The specific `TASK_00X_*.md` you are implementing.

Then inspect real state: `git status`, `git diff --stat`, and read the actual source files each task names.

## How To Work

- Implement ONE task at a time, in the recommended order (001 → 009). Do not expand scope.
- Each task lists Allowed Files and Forbidden Files/Actions. Obey them. If you must touch another file, add a one-line reason to this HANDOFF.
- Before coding a task, open the official docs in `REFERENCES.md` for that area and record (here or in the task file) the URLs + date + the exact API facts you used. **Do not code LangChain/LangGraph/aiogram from memory.** Pin to the installed versions (`pip show ...`).
- After each task: run its tests, `scripts/secret_scan.py`, and `scripts/run_all_debug_checks.py`; update `STATUS.md` and this `HANDOFF.md`.
- Keep everything behind flags and reversible. Never enable a Sprint 18 flag in production before local + server validation.

## Ground-Truth Facts About The Current Code (verified 2026-07-09)

- **Data layer is rich and mostly built.** `SaveApplicationNoteTool` (`app/tools/save_application_note.py`) creates/updates `Job`, `Contact`, `JobEvent`, `RawInput`, semantic `JobChunk`, all idempotent via `ActionHistoryService` + `build_idempotency_key`. Copy this structure for new write tools.
- **Schema** (`app/db/models.py`): `Job` (company_name, role_title, location, work_mode, status, applied_at, last_contacted_at, next_action, next_action_at, contact_*, summary, fit_summary, strengths, gaps, metadata), `JobAlias(job_id, alias)`, `Contact`, `RawInput`, `JobEvent(job_id, event_type, summary, content, source, occurred_at)`, `Reminder(job_id?, task, reminder_at, status, source_message_id, source_summary, contact_*, completed_at, cancelled_at, metadata)`, `JobChunk(job_id, chunk_text, embedding Vector(768))`, `ConversationTimeline(user_id, chat_id, message_id, turn_type, summary, related_job_id, related_reminder_id, ...)`, `DurableActionHistory`, `PendingClarification`.
- **Repositories** (`app/db/repositories.py`): `JobRepository` (create/find_by_company_name/find_by_company_and_role/update_job/list_open_jobs — **no delete**), `ContactRepository`, `JobEventRepository` (create_event/list_for_job), `ReminderRepository` (create/get/mark_done/cancel/**list_pending(up_to) — never called**/list_for_job — **no delete, no delivered marker**), `TimelineRepository` (record_turn/find_recent — now stores text in `summary`), `SemanticChunkRepository` (create_chunk/search(embedding,limit)), `ActionHistoryRepository`, `PendingClarificationRepository`.
- **LLM factory** (`app/ai/llm_factory.py`): `get_routing_llm`, `get_extraction_llm`, `get_conversational_llm` — Gemini via `langchain-google-genai` with API-key rotation. Config has `LLM_PROVIDER=gemini`, `LLM_MODEL_EXTRACTION`, `EMBEDDING_MODEL`, and multiple `GEMINI_API_KEY_*`. On the server this works (verified: 5 keys, `gemini-flash-lite-latest`).
- **Agent adapter** (`app/agent/jobhunter_agent.py`): `_handle_with_donna_graph` builds a per-request DonnaGraph harness and passes `planner`, `conversational_llm`, `donna_graph_checkpointer`, `session_factory`, and `conversation_history` (loaded via `_load_donna_history`; recorded via `_record_donna_turn`). Mirror this threading for the new extractor/resolver/agent.
- **Graph** (`app/graphs/donna_graph.py`): current router-style DonnaGraph with `_execute_*` tool executors, `_generate_conversational_reply` (now history-aware), `DonnaPlanner` primary + module `planner_node` fallback. **Keep this as the rollback path.**
- **Checkpointer** (`app/graphs/checkpointing.py`): production uses `AsyncPostgresSaver`. **Always** use `await graph.ainvoke(...)` / `await graph.aget_state(...)` — sync `get_state` raises `asyncio.InvalidStateError` (this was a live bug). Thread ids must be stable, <255 chars, and **must not contain `:`** (embedded in Telegram callback_data parsed by `.split(":")`; use `_`).
- **Main wiring** (`app/main.py`): `async with get_checkpoint_saver() as saver:` builds tools, runners, planner, conversational LLM, agent, `TelegramApp`, `TelegramDelivery(bot)`, then `await telegram_app.start_polling()`. Start the reminder worker (TASK_001) as an `asyncio.create_task` inside this scope; stop it in `finally`.
- **Buttons** (`app/presentation/buttons.py`): the delivery layer requires typed `ButtonSpec` (has `.validate()`), NOT plain dicts (this was a live bug). callback_data must start with `agent:`, be ≤64 bytes, and have no `:` inside a segment.

## Server Facts

- Host/user/key and paths: see Sprint 17 `HANDOFF.md`. Server runs Python 3.11.15, service `jobhunter-ai-v3.service`, one poller, `USE_DONNA_GRAPH=true`, `.env` chmod 600 (never print/overwrite).
- Deploy with rsync explicit-excludes (`.git`, `.venv`, `.env`, `.env.*`, `__pycache__`, `.pytest_cache`, `.DS_Store`, `*.pyc`); run `alembic upgrade head`; clear `__pycache__`; restart only `jobhunter-ai-v3.service`. Never start a second poller. Live testing via Telethon test accounts only (never the operator's personal account, never the bot token impersonating a user); session files chmod 600, never committed; sanitize all diagnostics.

## Safety Rules (every task)

- No secrets in logs/responses/commits. Do not print `.env`.
- One Telegram poller. Proactive worker only *sends*.
- Every write idempotent + audited; sensitive/destructive writes require approval.
- Agent loop bounded by `DONNA_MAX_AGENT_ITERATIONS`.
- Keep new behavior behind flags: `REMINDER_WORKER_ENABLED`, `USE_DONNA_AGENT`, `DONNA_STREAMING_ENABLED`, `AUTO_REMINDER_SUGGESTIONS_ENABLED` (+ existing `USE_DONNA_GRAPH`). Document rollback per task.
- Do not delete the user's real PostgreSQL data. Tests use temp SQLite.

## Flags Summary (add to app/config.py + .env.example + RUNTIME_CONFIGURATION.md)

| Flag (env) | Default | Effect |
|---|---|---|
| `REMINDER_WORKER_ENABLED` | true | Proactive due-reminder delivery worker (TASK_001) |
| `REMINDER_WORKER_INTERVAL_SECONDS` | 60 | Worker poll interval |
| `USE_DONNA_AGENT` | false | Use the bounded tool-calling agent (TASK_005) instead of the router |
| `DONNA_MAX_AGENT_ITERATIONS` | 4 | Hard cap on the agent tool loop |
| `AUTO_REMINDER_SUGGESTIONS_ENABLED` | true | Auto-propose case-linked reminders (TASK_006) |
| `DONNA_STREAMING_ENABLED` | false | Progressive Telegram streaming (TASK_007) |

## Progress (2026-07-09)

- **TASK 001 + 002 DONE on this track** (implemented + tested locally, Python 3.9:
  `258 passed, 7 skipped`, secret scan clean, debug checks OK). See STATUS.md for the file list.
- **Ownership split for parallel Codex work:** this track owns the entire shared spine
  (`models.py`, `repositories.py`, `config.py`, `main.py`, migrations, `save_application_note.py`).
  Codex (TASK 003 + 004) owns only new leaf files and must not touch shared files. The frozen
  repository/config interface Codex builds against is implemented here and documented in
  `CODEX_PROMPT_TASK_003_004.md` and STATUS.md ("Repository interface added").
- **Deviation from TASK 003/004 specs:** those specs told Codex to edit `repositories.py`; all
  those repo methods (`close_job`, `delete_job`, `delete_reminder`, `JobAliasRepository`) were
  moved to this track instead, to keep the parallel merge conflict-free.
- **Deviation from TASK 002 schema:** `user_strengths`/`user_gaps` were kept as `List[str]`
  (not `Optional[str]`) because existing non-owned tests construct them as lists; the model is a
  backward-compatible superset. `ApplicationExtraction` is now Pydantic v2.

## TASK 003 + 004 tool/resolver shapes (Codex — reviewed & verified 2026-07-09, for TASK 005 binding)

All verified: idempotent + action-history audited, use the frozen repo interface, no forbidden-file
edits, no duplicate repo methods, 10 new tests green, full suite `258 passed, 7 skipped`.

- `UpdateCaseTool(session_maker).execute(UpdateCaseInput)` →
  `UpdateCaseInput{user_id, chat_id, message_id, job_id, event_type, summary, content?, job_field_updates={}}`,
  `UpdateCaseOutput{success, job_id?, event_id?, action_history_id?, applied_updates{}, warnings[]}`.
  Allowlisted `job_field_updates`: status, location, work_mode, next_action, next_action_at,
  last_contacted_at, contact_name, contact_email, contact_phone, summary (unknown keys → warning, not written).
- `CloseCaseTool(session_maker).execute(CloseCaseInput{..., job_id, status="closed"})` →
  `CloseCaseOutput{success, job_id?, action_history_id?, event_id?, warnings[]}` (logs status_change event).
- `DeleteCaseTool(session_maker).execute(DeleteCaseInput{..., job_id})` →
  `DeleteCaseOutput{success, job_id?, action_history_id?, deleted: bool, warnings[]}` (destructive; approval-gate in TASK 005).
- Reminder delete: `ReminderActionTool` now accepts `ReminderActionInput.action_type="delete"`;
  safe no-op success when the reminder is missing.
- `CaseResolver(session_factory, config, llm=None).resolve(*, message_text, extraction=None, explicit_company=None, reply_company=None, active_job_id=None)` →
  `CaseResolution{job_id?, company_name?, source, confidence, candidates[], needs_clarification}`.
  Order: explicit → reply → active → alias → semantic(≥0.75) → LLM(≥0.75, 2–3 cands) → ask.
  `app/ai/embeddings.py embed_text(text, config)` returns a 768-dim vector or None (dim-guarded, never throws).

Follow-ups for TASK 005 / later (not blockers): nothing creates `JobAlias` rows yet (alias upkeep
is a TASK 005 concern); the real pgvector `search` runs on PostgreSQL only (SQLite tests get []).

## TASK 008 — generalized approval grammar (DONE, self, 2026-07-09)

- Callback grammar: `agent:appr:<action>:<approval_id>` where action ∈ {approve, reject, confirmdelete}.
  `approval_id` == the agent graph thread key (sanitized `[A-Za-z0-9_]`, capped 38 so the longest
  prefix `agent:appr:confirmdelete:` keeps callback_data ≤64 bytes AND round-trips exactly → resume
  never targets the wrong thread). `_thread_key` and `_safe_approval_id` both cap at 38 so they agree.
- Mapping: `telegram_callbacks.py` sets `pending_callback_action` = "confirm" for approve/confirmdelete,
  "cancel" for reject; the agent's `handle_callback` turns "confirm" → `Command(resume={"decision":"approve"})`.
- Approval payload (from `_approval_payload`): `{type:"agent_write_approval", allowed_decisions,
  workflow_id, action_type, summary, args, destructive, buttons}` — all JSON-safe.
- Scenario cards: `app/presentation/approval_cards.py` (`build_approval_for_tool(tool_name, args,
  approval_id) -> (CardPayload, buttons, destructive)`); destructive deletes use the cautious
  `confirmdelete` button.

## TASK 009 — local half DONE (self, 2026-07-09); server validation PENDING

Local: `tests/integration/test_sprint18_end_to_end.py`, `scripts/debug_sprint18_smoke.py` (wired into
`run_all_debug_checks.py`), `docs/SPRINT18_ACCEPTANCE_REPORT.md`. Full suite `284 passed, 8 skipped`.
Server deploy + live Telethon acceptance + rollback gate deferred to a dedicated session — see the
acceptance report §"PENDING". Do NOT enable any Sprint 18 flag in production before that gate passes.

## Next

TASK 009 server validation (fresh session): deploy flags-off → `alembic upgrade head` → server suite on
3.11 → controlled Telethon acceptance flags-on → rollback gate → record verdict in the acceptance report.
