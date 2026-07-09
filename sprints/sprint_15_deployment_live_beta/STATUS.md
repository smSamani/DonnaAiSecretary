# Sprint 15 Status

**Current Task**: DONNA_AGENT_LOOP_PHASE_F_PERSISTENT_STATE_AND_AGENT_ADAPTER
**Status**: DONE locally; not deployed

## Completed
- Completed Donna Agent Loop Phase F:
  - Added persistent DonnaGraph thread/workflow state using the existing `pending_clarifications` table.
  - Added `DonnaGraphStateStore` as a minimal persistence boundary without a new schema.
  - Added `persistent_state=True` harness mode for DB-backed cross-request resume.
  - Added a disabled-by-default local `JobHunterAgent` adapter behind `USE_DONNA_GRAPH`.
  - Verified the default `JobHunterAgent` path is unchanged when DonnaGraph is disabled.
  - Verified local adapter behavior when explicitly enabled:
    - messy Finglish reminder flow;
    - casual Finglish conversation;
    - save-note selection/execution;
    - read-memory selection/execution.
  - Added Phase F E2E coverage:
    - `tests/e2e/test_donna_graph_persistence.py`;
    - `tests/e2e/test_jobhunter_agent_donna_graph_adapter.py`.
  - Acceptance result: 15 passed.
  - DB-backed DonnaGraph E2E result: 3 passed.
  - Persistent DonnaGraph E2E result: 3 passed.
  - Local `JobHunterAgent` adapter E2E result: 4 passed.
  - Existing runtime remains untouched by default and is not wired to Telegram.
  - No deployment performed.
- Completed Donna Agent Loop Phase E:
  - Added optional DB-backed DonnaGraph harness mode with request-scoped `session_factory` injection.
  - Replaced harness-only writes with controlled DB-backed tool execution behind `tool_execution_node` for:
    - `create_reminder`;
    - `reminder_action` Mark Done and Cancel Reminder;
    - `save_note`;
    - `read_memory`.
  - Added file-backed SQLite E2E coverage in `tests/e2e/test_donna_graph_db_tools.py`.
  - Verified normalized reminder creation persists through `CreateReminderTool`.
  - Verified duplicate Confirm does not create duplicate reminders.
  - Verified Mark Done and Cancel Reminder persist through `ReminderActionTool`.
  - Verified duplicate Mark Done/Cancel and cross-state actions are safe and natural.
  - Verified save note persists through `SaveApplicationNoteTool`.
  - Verified read memory executes through `ReadApplicationMemoryTool`.
  - Acceptance result: 15 passed, 0 xfailed.
  - DB-backed DonnaGraph E2E result: 3 passed.
  - Existing runtime remains untouched and is not wired to DonnaGraph yet.
  - No deployment performed.
- Completed Donna Agent Loop Phase D:
  - Migrated deterministic conversational response behavior into the local DonnaGraph harness.
  - Added reply-context response behavior that uses replied-to message text.
  - Added read-memory selection through controlled `tool_calls`, `observations`, and `final_response`.
  - Added save-note selection through controlled `tool_calls`, `observations`, and `final_response`.
  - Preserved unsupported/low-confidence safety: no tool calls and no created reminders.
  - Acceptance result: 15 passed, 0 xfailed.
  - Existing runtime remains untouched and is not wired to DonnaGraph yet.
  - No deployment performed.
- Completed Donna Agent Loop Phase C:
  - Migrated reminder action button behavior into local DonnaGraph harness.
  - Added explicit controlled `tool_execution_node` behavior for allowlisted `create_reminder` and `reminder_action`.
  - Added `observation_node` result capture and final-response composition from tool results.
  - Kept tool execution in a local in-memory controlled adapter; production DB-backed tools are not wired yet.
  - Implemented Mark Done, Cancel Reminder, and Edit Time behavior.
  - Added idempotency/cross-state acceptance coverage:
    - duplicate Mark Done is safe;
    - duplicate Cancel Reminder is safe;
    - Cancel after Mark Done is safe;
    - Mark Done after Cancel is safe.
  - Acceptance result: 9 passed, 6 xfailed.
  - Existing runtime remains untouched and is not wired to DonnaGraph yet.
  - No deployment performed.
- Completed Donna Agent Loop Phase B skeleton:
  - Added `app/graphs/donna_graph.py`.
  - Defined `DonnaGraphState`.
  - Exported `create_donna_graph_test_harness(now_local: str)`.
  - Added deterministic in-memory `handle_message(...)`, `handle_callback(...)`, and `seed_reminder(...)` harness methods.
  - Implemented first graph-shaped reminder path:
    - messy Finglish reminder normalization;
    - missing-time clarification with pending workflow state;
    - follow-up time resume using the same workflow id;
    - confirmation creates one normalized reminder;
    - cancellation is idempotent and creates no reminder;
    - unsupported/low-confidence requests do not call tools.
  - Acceptance result: 7 passed, 7 xfailed.
  - Existing runtime remains untouched and is not wired to DonnaGraph yet.
  - No deployment performed.
- Completed Donna Agent Loop Phase A:
  - Added `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`.
  - Added `tests/acceptance/test_donna_agent_loop_acceptance.py`.
  - Acceptance tests define the expected future DonnaGraph loop behavior without rewriting runtime code.
  - Current result: 2 acceptance contract/meta tests pass; 12 DonnaGraph behavior tests xfail pending Phase B.
  - Local `scripts/run_all_debug_checks.py` passed.
  - Local `scripts/secret_scan.py` passed.
- Created `docs/DONNA_AGENT_LOOP_REDESIGN.md` from official LangChain/LangGraph docs.
- Completed TASK_085_SECRETARY_PERSONA_AND_CONVERSATIONAL_RESPONSE.
- Handled conversational deployment bugs (LLM output formats crashing `aiogram`).
- Completed TASK_086_DONNA_PERSONA_REPLY_CONTEXT_AND_UX_POLISH:
  - Updated AgentRequest to parse and carry `reply_text`, `reply_summary`, and `reply_from_bot`.
  - Refactored `AgentRouter` to accept minimal `routing_context` to handle context-dependent routing (e.g., user replying "done" to a reminder).
  - Hardcoded clarification strings (e.g., `missing_reminder_time`) into natural language variants ("What time should I remind you?").
  - Included a markdown sanitizer `telegram_markdown_to_html` to prevent Telegram ParseMode.HTML crashes on `**bold**` or `* list` outputs.
  - Formally injected the Donna persona and full system capability listing into the conversational prompt to prevent hallucinations.
- All unit, debug, and script checks pass locally.
- Deployed TASK_086 to server (`<SERVER_IP>`).
- Server `secret_scan` and `run_all_debug_checks.py` passed cleanly.
- `jobhunter-ai-v3.service` running correctly as exactly one instance.

## Remaining in TASK 086
- None. Task is complete and successfully deployed live.

## Next Steps
- Start the next phase only when explicitly requested:
  - add remaining DonnaGraph DB-backed coverage for `list_inventory` and reminder Edit Time persistence if low-risk;
  - harden the adapter around production configuration and rollout checks;
  - keep Telegram wiring/deployment as a separate later rollout step.
- Do not deploy Phase F by itself; it is a local adapter milestone.

## Donna Agent Loop Phase F Persistent State And Agent Adapter

**Status**: DONE locally; not deployed

### Scope
- Added persistent DonnaGraph state and a local `JobHunterAgent` adapter.
- Preserved existing `JobHunterAgent` behavior by default.
- Did not connect DonnaGraph to live Telegram.
- Did not deploy.
- Did not add ReAct, dynamic tool invention, or V1 fallback.

### Persistence Details
- Persistent state reuses `pending_clarifications`.
- `resume_thread_id` stores the DonnaGraph workflow/thread id.
- `metadata_json` stores normalized DonnaGraph workflow state:
  - normalized task/date/datetime;
  - missing fields;
  - approval status/request;
  - created reminder references;
  - audit/status fields.
- No new database migration was added.

### Feature Flag
- Flag name: `USE_DONNA_GRAPH`.
- Default: false.
- Constructor override for local tests: `JobHunterAgent(use_donna_graph=True, ...)`.
- When false, the existing agent planner/router/workflow path is used.

### Validation
- `python3 -m pytest tests/acceptance -q`: 15 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_db_tools.py -q`: 3 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_persistence.py -q`: 3 passed.
- `python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q`: 4 passed.
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

### Remaining Local Limitations
- DonnaGraph is not wired into Telegram/live runtime.
- `USE_DONNA_GRAPH` remains disabled by default.
- Planner behavior is still deterministic in local DonnaGraph mode.
- Edit Time persistence remains incomplete.
- `list_inventory` is not yet DB-backed in DonnaGraph.

## Donna Agent Loop Phase E DB-Backed Tool Execution

**Status**: DONE locally; not deployed

### Scope
- Added optional DB-backed controlled tool execution to the local DonnaGraph harness.
- Preserved the existing `JobHunterAgent` and Telegram runtime.
- Did not connect DonnaGraph to the live bot.
- Did not add ReAct, dynamic tool invention, or V1 fallback.

### Files Added/Updated
- `app/graphs/donna_graph.py`
- `tests/e2e/test_donna_graph_db_tools.py`
- `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`
- `docs/DONNA_AGENT_LOOP_REDESIGN.md`

### DB-Backed Tool Coverage
- `create_reminder`: real `CreateReminderTool` with normalized task/datetime and durable action history.
- `reminder_action`: real `ReminderActionTool` for Mark Done and Cancel Reminder, with pre-checked cross-state safety.
- `save_note`: real `SaveApplicationNoteTool` persists job/raw input/event memory.
- `read_memory`: real `ReadApplicationMemoryTool` reads saved company memory.

### Remaining Local Limitations
- DonnaGraph is still not wired into `JobHunterAgent` or Telegram.
- Planner behavior remains deterministic in the harness.
- Edit Time asks for a new time but does not yet persist an edited reminder time through a DB-backed flow.
- `list_inventory` is not yet DB-backed in DonnaGraph.

### Validation
- `python3 -m pytest tests/acceptance -q`: 15 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_db_tools.py -q`: 3 passed.
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

## Donna Agent Loop Phase D Non-Reminder Branches

**Status**: DONE locally; not deployed

### Scope
- Added non-reminder behavior to the local DonnaGraph harness.
- Preserved the existing `JobHunterAgent` and Telegram runtime.
- Did not connect DonnaGraph to the live bot.
- Did not add ReAct, dynamic tool invention, or V1 fallback.

### Files Added/Updated
- `app/graphs/donna_graph.py`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`
- `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`

### Passing Acceptance Tests
- All current Donna Agent Loop acceptance tests pass:
  - messy Finglish reminder normalization;
  - reminder follow-up resume;
  - confirm reminder;
  - cancel pending reminder;
  - reminder action buttons;
  - reminder action idempotency/cross-state safety;
  - casual Finglish/Persian conversation;
  - reply context;
  - memory query selection;
  - save note selection;
  - unsupported/low-confidence tool-call guard;
  - internal state leak guard.

### Remaining Xfail Acceptance Tests
- None in the current Phase A-D acceptance suite.

### Validation
- `python3 -m pytest tests/acceptance -q`: 15 passed.
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

## Donna Agent Loop Phase C Reminder Actions

**Status**: DONE locally; not deployed

### Scope
- Added reminder action behavior to DonnaGraph harness.
- Preserved the existing `JobHunterAgent` and Telegram runtime.
- Did not connect DonnaGraph to the live bot.
- Did not add ReAct, dynamic tool invention, or V1 fallback.

### Files Added/Updated
- `app/graphs/donna_graph.py`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`
- `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`

### Passing Acceptance Tests
- Acceptance contract covers required scenarios.
- Internal state leak terms are guarded.
- Messy Finglish reminder normalization.
- Reminder follow-up time resumes same pending workflow.
- Confirm reminder creates normalized reminder and completes pending workflow.
- Cancel pending reminder is safe and idempotent.
- Reminder action buttons:
  - Mark Done;
  - Cancel Reminder;
  - Edit Time.
- Reminder action idempotency/cross-state safety.
- Unsupported/low-confidence requests do not call tools.

### Remaining Xfail Acceptance Tests
- Casual Finglish/Persian conversation.
- Reply context.
- Memory query selection.
- Save note selection.

### Validation
- `python3 -m pytest tests/acceptance -q`: 9 passed, 6 xfailed.
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

## Donna Agent Loop Phase B Skeleton

**Status**: DONE locally; not deployed

### Scope
- Added the first DonnaGraph skeleton and deterministic test harness.
- Did not remove or replace `JobHunterAgent`.
- Did not connect DonnaGraph to Telegram/live bot.
- Did not add ReAct, dynamic tool invention, or V1 fallback.

### Files Added/Updated
- `app/graphs/donna_graph.py`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`
- `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`

### Passing Acceptance Tests
- Acceptance contract covers required scenarios.
- Internal state leak terms are guarded.
- Messy Finglish reminder normalization.
- Reminder follow-up time resumes same pending workflow.
- Confirm reminder creates normalized reminder and completes pending workflow.
- Cancel pending reminder is safe and idempotent.
- Unsupported/low-confidence requests do not call tools.

### Remaining Xfail Acceptance Tests
- Reminder action buttons.
- Casual Finglish/Persian conversation.
- Reply context.
- Memory query selection.
- Save note selection.

### Validation
- `python3 -m pytest tests/acceptance -q`: 7 passed, 7 xfailed.
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

## Donna Agent Loop Phase A Acceptance Tests

**Status**: DONE locally; not deployed

### Scope
- This phase created acceptance tests and criteria for the future DonnaGraph agent loop.
- It did not rewrite `JobHunterAgent`.
- It did not patch live runtime behavior.
- It did not deploy to the Ubuntu server.

### Files Added
- `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`

### Acceptance Coverage
- Messy Finglish reminder normalization.
- Reminder follow-up resume.
- Confirm reminder.
- Cancel pending reminder.
- Reminder action buttons.
- Casual Finglish/Persian conversation.
- Reply context.
- Memory query selection.
- Save note selection.
- Unsupported/low-confidence tool-call guard.
- User-facing internal state leak guard.

### Validation
- `python3 -m pytest tests/acceptance -q`: 2 passed, 12 xfailed.
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

### Phase B Entry Point
- Implement a DonnaGraph skeleton and test harness:
  - `app.graphs.donna_graph.create_donna_graph_test_harness(now_local: str)`
  - async `handle_message(...)`
  - async `handle_callback(...)`
  - async/regular `seed_reminder(...)`
- First target: make the xfailed acceptance tests execute against graph-owned state without moving every production workflow at once.

## Live Beta Callback Router Registration Fix

**Status**: DONE and deployed

### Root Cause
- Confirm/Cancel callback data and callback filter were correct:
  - `agent:int:confirm:<thread_id>`
  - `agent:int:cancel:<thread_id>`
  - `F.data.startswith("agent:")`
- The callback router was not registered with the aiogram `Dispatcher`.
- Result: inline button `CallbackQuery` updates were silently dropped.

### Fix
- `TelegramApp.register_handlers()` now registers both:
  - `app.transport.telegram_handlers.router`
  - `app.transport.telegram_callbacks.router`
- Dispatcher kwargs are still injected for both handler types:
  - `agent`
  - `delivery`
  - `allowed_users`
  - `agent_timeout_seconds`
- `_handlers_registered` idempotency is preserved.

### Tests
- Local targeted transport callback tests passed: 9 tests.
- Local broader `tests/transport tests/agent tests/e2e` passed: 58 tests.
- Local `scripts/run_all_debug_checks.py` passed.
- Local `scripts/secret_scan.py` passed.
- Server `scripts/secret_scan.py` passed.
- Server `scripts/run_all_debug_checks.py` passed.
- Server-side router assertion passed:
  - message router registered;
  - callback router registered;
  - router count is 2;
  - registration remains idempotent.

### Deployment
- Fix deployed to `/home/ubuntu/JobHuntingAiSecretaryV3`.
- Server `.env` was not overwritten.
- `jobhunter-ai-v3.service` restarted.
- Service is active.
- V3 poller process count is 1.
- Fresh logs show polling startup and webhook cleanup without secrets.

### Manual Retest Needed
1. Send `Mishe yadam bendazi ke farda ba Sasan beram bashgah?`
2. Confirm/Cancel buttons should appear.
3. Press Confirm and verify the spinner stops and callback is handled.
4. Start another reminder.
5. Press Cancel and verify the spinner stops and Donna replies: `Done - I won't set that reminder.`

## Live Beta Deployment Recovery

**Status**: RECOVERED and validated

### Incident
- A scoped deployment accidentally used `rsync --relative ... ./`.
- This copied more than intended into `/home/ubuntu/JobHuntingAiSecretaryV3`.
- Server `.env` was overwritten, had `0644` permissions, and was missing `TELEGRAM_AGENT_TIMEOUT_SECONDS`.
- Server `.venv` was overwritten by the local macOS virtualenv and was unusable on Ubuntu.

### Recovery Completed
- Recovered the correct live-beta environment from the still-running service process.
- Restored `.env` from the recovered process environment.
- Set `.env` to `0600`.
- Verified required env keys by key name only.
- Removed only the project `.venv`.
- Recreated `.venv` on Ubuntu using Python `3.10.12`.
- Installed test/debug dependencies via `pip install -e ".[test]"`.

### Final Validation
- Server `scripts/secret_scan.py` passed.
- Server `scripts/run_all_debug_checks.py` passed.
- Cache cleared after validation.
- `jobhunter-ai-v3.service` restarted after validation.
- Service is active.
- Main PID after restart: `61369`.
- Exact V3 poller process count: `1`.
- Old V1/V2 process count: `0`.
- Recent logs contain no known secrets from `.env`.
- `.env` permissions are `0600`.
- `.venv` is Linux-created and points to `/usr/bin/python3`.

### Deployment Safety Note
- Do not use `rsync --relative ... ./` again.
- Use explicit excludes for full syncs or scoped file paths without trailing `./`.

## Donna Reasoning Planner Live Beta Fix

**Status**: DEPLOYED and validated

### Root Cause
- The reminder graph used raw user text as the reminder task.
- Pending reminder state did not retain normalized task/date metadata.
- Follow-up time answers could resume the graph but still preserve raw Finglish task text.
- Reminder action callbacks could still fall into natural-language ambiguity handling and show generic clarification text.

### Fix Completed Locally
- Added `app.ai.donna_planner.DonnaPlanner`.
- Planner returns structured Pydantic decisions only.
- Planner supports structured LLM reasoning with deterministic fallback.
- `JobHunterAgent` now invokes the planner before controlled dispatch.
- Reminder creation uses `normalized_task` and `normalized_datetime_local` when available.
- Pending clarification rows store normalized task, date, language, and clarification/confirmation prompt metadata.
- `11:30 sobh` preserves minutes and combines with pending reminder date.
- Mark Done, Cancel Reminder, and Edit Time callbacks route to explicit, natural outcomes.

### Local Validation
- `tests/ai tests/agent tests/e2e tests/transport tests/utils` passed: 77 tests.
- `scripts/run_all_debug_checks.py` passed.
- `scripts/secret_scan.py` passed.

### Server Validation and Deployment
- Scoped deployment copied only explicit code/test/doc files.
- `.env` was not copied.
- `.venv` was not copied.
- Targeted planner/callback/reminder e2e tests passed on server: 17 tests.
- Broader server suite passed: 77 tests.
- Server `scripts/run_all_debug_checks.py` passed.
- Server `scripts/secret_scan.py` passed.
- macOS `._*` sidecar artifacts from the tar transfer were removed before final checks.
- Cache cleared after validation.
- `jobhunter-ai-v3.service` restarted after validation.
- Service is active.
- Exact V3 poller process count: `1`.
- Old V1/V2 process count: `0`.
- `.env` permissions: `0600`.
- Recent logs contain no known secrets.

### Manual Retest Needed After Deploy
1. `Salam`
2. `Khoobi?`
3. `mishe farda yadam bendazi ke ba sasan beram bashgah`
4. `11:30 sobh`
5. Confirm and verify saved task is `Go to the gym with Sasan` or similarly normalized.
6. Press Mark Done.
7. Create another reminder and press Cancel Reminder.
8. Confirm no raw `Needs clarification` or `missing_` codes appear.
