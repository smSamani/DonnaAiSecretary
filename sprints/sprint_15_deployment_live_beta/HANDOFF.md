# Sprint 15 Handoff

## Current State
The JobHunting Ai Secretary V3 is live on the server (`<SERVER_IP>`).
- We have successfully deployed the Conversational UX update (TASK 086).
- The bot handles general chitchat and safe contextual fallback using the Donna persona.
- Clarification requests are natural.
- Markdown lists and bold text are safely parsed to HTML.
- The `AgentRouter` supports explicit reply context.
- System processes have been verified: only one V3 poller is active, no V1/V2 ghosts.
- Donna Agent Loop Phase F is complete locally:
  - DonnaGraph pending workflow state now persists through the existing `pending_clarifications` table;
  - separate requests/sessions can resume missing-time, confirmation, cancellation, and reminder-action flows;
  - `JobHunterAgent` has a local DonnaGraph adapter behind `USE_DONNA_GRAPH`;
  - `USE_DONNA_GRAPH` defaults to false, so existing runtime behavior is unchanged by default;
  - local adapter E2E coverage is now 4 passed;
  - persistent DonnaGraph E2E coverage is now 3 passed;
  - current live runtime is not wired to DonnaGraph;
  - no deployment was performed for Phase F.
- Donna Agent Loop Phase E is complete locally:
  - DonnaGraph harness now supports optional DB-backed controlled tool execution;
  - request-scoped `session_factory` injection is used for real tool calls;
  - `create_reminder`, `reminder_action`, `save_note`, and `read_memory` execute through production tools in local harness mode;
  - DB-backed E2E coverage is now 3 passed;
  - acceptance remains 15 passed, 0 xfailed;
  - current live runtime is not wired to DonnaGraph yet;
  - no deployment was performed for Phase E.
- Donna Agent Loop Phase D is complete locally:
  - conversational response, reply context, read-memory selection, and save-note selection now pass inside DonnaGraph harness;
  - acceptance is now 15 passed, 0 xfailed;
  - current live runtime is not wired to DonnaGraph yet;
  - no deployment was performed for Phase D.
- Donna Agent Loop Phase C is complete locally:
  - reminder action buttons are implemented in DonnaGraph harness;
  - controlled tool-execution/observation/final-response boundaries exist in the harness;
  - acceptance is now 9 passed, 6 xfailed;
  - current live runtime is not wired to DonnaGraph yet;
  - no deployment was performed for Phase C.
- Donna Agent Loop Phase B is complete locally:
  - `app/graphs/donna_graph.py` exists;
  - `DonnaGraphState` exists;
  - `create_donna_graph_test_harness(now_local: str)` exists;
  - the first reminder skeleton path passes acceptance;
  - current live runtime is not wired to DonnaGraph yet;
  - no deployment was performed for Phase B.
- Donna Agent Loop Phase A is complete locally:
  - acceptance criteria are documented;
  - executable acceptance tests exist;
  - behavior tests xfail pending Phase B DonnaGraph implementation;
  - no runtime rewrite or deployment was performed for Phase A.

## Recent Tasks
- `TASK_085_SECRETARY_PERSONA_AND_CONVERSATIONAL_RESPONSE` - Done and deployed.
- `TASK_086_DONNA_PERSONA_REPLY_CONTEXT_AND_UX_POLISH` - Done and deployed.

## Next Agent Actions
1. Wait for explicit instruction before starting the next DonnaGraph phase.
2. Recommended next phase should complete remaining local DonnaGraph capability gaps, especially `list_inventory` and reminder Edit Time persistence if low-risk.
3. Do not wire DonnaGraph into Telegram/live runtime until a separate integration phase is requested.
4. Do not deploy Phase F by itself.
5. Do not add ReAct, dynamic tool invention, V1 fallback, or direct DB writes from Telegram handlers.

## Donna Agent Loop Phase F Persistent State And Agent Adapter

Status: done locally; not deployed.

Purpose:
- Add durable DonnaGraph thread state.
- Add a controlled local `JobHunterAgent` adapter behind a feature flag.
- Keep the live beta runtime unchanged unless DonnaGraph is explicitly enabled later.

Files added/modified:
- `app/graphs/donna_graph.py`
- `app/agent/jobhunter_agent.py`
- `app/config.py`
- `app/db/repositories.py`
- `tests/e2e/test_donna_graph_persistence.py`
- `tests/e2e/test_jobhunter_agent_donna_graph_adapter.py`
- `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`
- `docs/DONNA_AGENT_LOOP_REDESIGN.md`
- `sprints/sprint_15_deployment_live_beta/STATUS.md`
- `sprints/sprint_15_deployment_live_beta/HANDOFF.md`
- `sprints/CURRENT_TASK.md`

Persistence implementation:
- Reuses `pending_clarifications`; no migration added.
- `resume_thread_id` stores the stable DonnaGraph workflow/thread id.
- `metadata_json` stores DonnaGraph workflow state:
  - normalized task;
  - normalized date/datetime;
  - missing fields;
  - approval state/request;
  - created reminder references;
  - workflow status/audit fields.
- `DonnaGraphStateStore` is the graph persistence boundary.

Feature flag:
- Name: `USE_DONNA_GRAPH`.
- Default: false.
- Local test override: `JobHunterAgent(use_donna_graph=True, ...)`.
- Disabled behavior: existing `JobHunterAgent` planner/router/workflow path remains active.
- Enabled behavior: supported local scenarios route through DonnaGraph.

What Phase F proves:
- First reminder message creates persisted graph state.
- Follow-up time resumes persisted state from a separate request/session.
- Confirm callback resumes persisted state and creates one normalized reminder.
- Duplicate Confirm across sessions does not duplicate reminders.
- Cancel callback marks persisted workflow cancelled without creating a reminder.
- Mark Done callback updates a persisted reminder from a separate request/session.
- Local `JobHunterAgent` adapter handles messy Finglish reminder, casual Finglish conversation, save note, and read memory when explicitly enabled.
- User-facing responses are checked for internal-state leaks.

Validation:
- `python3 -m pytest tests/acceptance -q`: 15 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_db_tools.py -q`: 3 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_persistence.py -q`: 3 passed.
- `python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q`: 4 passed.
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

Current runtime status:
- `JobHunterAgent` was not removed or replaced.
- Existing runtime behavior remains unchanged by default.
- Telegram/live bot was not connected to DonnaGraph.
- No server deployment occurred.

Remaining limitations:
- Planner behavior remains deterministic in local DonnaGraph mode.
- Edit Time still asks for a natural follow-up but is not DB-backed/persisted yet.
- `list_inventory` is not yet DB-backed in DonnaGraph.
- Live rollout remains pending a separate explicit phase.

Recommended next phase:
- Phase G should fill the remaining local capability gaps (`list_inventory`, Edit Time persistence) and add rollout-readiness checks before any Telegram wiring.

## Donna Agent Loop Phase E DB-Backed Tool Execution

Status: done locally; not deployed.

Purpose:
- Replace harness-only tool behavior with DB-backed controlled tool execution while keeping DonnaGraph local-only.
- Prove that planner decisions still flow through allowlisted `tool_execution_node` paths.
- Preserve the current live beta runtime until a later deliberate integration phase.

Files added/modified:
- `app/graphs/donna_graph.py`
- `tests/e2e/test_donna_graph_db_tools.py`
- `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`
- `docs/DONNA_AGENT_LOOP_REDESIGN.md`
- `sprints/sprint_15_deployment_live_beta/STATUS.md`
- `sprints/sprint_15_deployment_live_beta/HANDOFF.md`
- `sprints/CURRENT_TASK.md`

What Phase E added:
- Optional DB-backed harness mode:
  - `create_donna_graph_test_harness(now_local, session_factory, use_real_tools=True)`.
- Request-scoped session factory injection.
- Real controlled tool execution for:
  - `CreateReminderTool`;
  - `ReminderActionTool` for Mark Done and Cancel Reminder;
  - `SaveApplicationNoteTool`;
  - `ReadApplicationMemoryTool`.
- File-backed SQLite E2E tests covering:
  - normalized reminder creation;
  - duplicate Confirm idempotency;
  - persisted Mark Done and Cancel Reminder;
  - duplicate action safety;
  - Cancel after Done and Mark Done after Cancel safe no-write responses;
  - save-note persistence;
  - read-memory execution after saved note.

Acceptance test result:
- `python3 -m pytest tests/acceptance -q`: 15 passed.

DB-backed E2E result:
- `python3 -m pytest tests/e2e/test_donna_graph_db_tools.py -q`: 3 passed.

Validation:
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

Current runtime status:
- `JobHunterAgent` was not removed or replaced.
- Telegram/live bot was not connected to DonnaGraph.
- No server deployment occurred.

Remaining limitations:
- Planner behavior remains deterministic in local harness mode.
- Edit Time asks for a natural follow-up but is not yet a DB-backed edit-time persistence flow.
- `list_inventory` is not yet DB-backed in DonnaGraph.
- DonnaGraph needs persistent checkpoint/thread-state integration before live wiring.

Recommended next phase:
- Add persistent DonnaGraph checkpoint/thread state and a controlled local adapter from `JobHunterAgent` into DonnaGraph.
- Keep live Telegram deployment for a later explicit rollout after local adapter tests pass.

## Donna Agent Loop Phase D Non-Reminder Branches

Status: done locally; not deployed.

Purpose:
- Finish the Phase A-D local DonnaGraph acceptance contract.
- Add non-reminder branches while preserving controlled tool boundaries.
- Keep the live beta runtime untouched until a later integration phase.

Files added/modified:
- `app/graphs/donna_graph.py`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`
- `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`
- `sprints/sprint_15_deployment_live_beta/STATUS.md`
- `sprints/sprint_15_deployment_live_beta/HANDOFF.md`
- `sprints/CURRENT_TASK.md`

What Phase D added:
- Conversational response branch for casual Persian/Finglish messages.
- Reply-context response branch that uses replied-to message text.
- Read-memory selection:
  - `action_type=read_memory`;
  - `normalized_company`;
  - `requires_tool=True`;
  - `tool_calls=[read_memory]`;
  - observation/final response generated from a controlled harness adapter.
- Save-note selection:
  - `action_type=save_note`;
  - `normalized_company`;
  - `normalized_note`;
  - `requires_tool=True`;
  - `tool_calls=[save_note]`;
  - observation/final response generated from a controlled harness adapter.
- Unsupported/low-confidence safety remains no-tool/no-write.

Acceptance test result:
- `python3 -m pytest tests/acceptance -q`: 15 passed.

Still xfailed:
- None in the current acceptance suite.

Validation:
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

Current runtime status:
- `JobHunterAgent` was not removed or replaced.
- Telegram/live bot was not connected to DonnaGraph.
- No server deployment occurred.

Recommended next phase:
- Phase E should replace local harness adapters with real DB-backed controlled tools behind the DonnaGraph tool-execution node and add request-scoped session tests.
- Keep the live Telegram runtime unchanged until a later explicit integration phase.

## Donna Agent Loop Phase C Reminder Actions

Status: done locally; not deployed.

Purpose:
- Migrate reminder action button behavior into DonnaGraph harness.
- Introduce explicit controlled tool-execution, observation, and final-response boundaries.
- Keep the live beta runtime untouched until a later deliberate integration phase.

Files added/modified:
- `app/graphs/donna_graph.py`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`
- `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`
- `sprints/sprint_15_deployment_live_beta/STATUS.md`
- `sprints/sprint_15_deployment_live_beta/HANDOFF.md`
- `sprints/CURRENT_TASK.md`

What Phase C added:
- `tool_execution_node` behavior for allowlisted `create_reminder` and `reminder_action`.
- `observation_node` for normalized tool outcomes.
- `final_response_node` responses derived from tool results.
- In-memory controlled adapter behavior for reminder actions.
- Mark Done button behavior.
- Cancel Reminder button behavior.
- Edit Time button behavior.
- Safe duplicate Mark Done.
- Safe duplicate Cancel Reminder.
- Safe Cancel after Mark Done.
- Safe Mark Done after Cancel.

Acceptance test result:
- `python3 -m pytest tests/acceptance -q`: 9 passed, 6 xfailed.

Passing:
- contract coverage;
- internal state leak guard;
- messy Finglish reminder normalization;
- reminder follow-up resume;
- confirm reminder;
- cancel pending reminder;
- reminder action buttons;
- reminder action idempotency/cross-state safety;
- unsupported/low-confidence tool-call guard.

Still xfailed:
- casual Finglish/Persian conversation;
- reply context;
- memory query selection;
- save note selection.

Validation:
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

Current runtime status:
- `JobHunterAgent` was not removed or replaced.
- Telegram/live bot was not connected to DonnaGraph.
- No server deployment occurred.

Recommended next phase:
- Phase D should migrate conversational/reply-context/read-memory/save-note planning into DonnaGraph.
- Keep writes behind allowlisted tool-execution nodes.
- Do not wire DonnaGraph to live Telegram until all acceptance branches are passing and a separate integration phase is requested.

## Donna Agent Loop Phase B Skeleton

Status: done locally; not deployed.

Purpose:
- Introduce the first DonnaGraph shape without rewriting the live runtime.
- Make the Phase A acceptance harness importable and executable.
- Turn the first reminder workflow acceptance scenarios from xfail to pass.

Files added/modified:
- `app/graphs/donna_graph.py`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`
- `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`
- `sprints/sprint_15_deployment_live_beta/STATUS.md`
- `sprints/sprint_15_deployment_live_beta/HANDOFF.md`
- `sprints/CURRENT_TASK.md`

What the skeleton does:
- Defines `DonnaGraphState`.
- Exports `create_donna_graph_test_harness(now_local: str)`.
- Provides deterministic in-memory `handle_message(...)`, `handle_callback(...)`, and `seed_reminder(...)`.
- Handles messy Finglish reminder normalization for:
  - `mishe farda yadam bendazi ke ba sasan beram bashgah`
  - normalized task: `Go to the gym with Sasan`
  - inferred date: tomorrow from `now_local`
  - missing time clarification
- Resumes pending reminder workflow for:
  - `11:30 sobh`
  - same workflow id
  - normalized datetime at 11:30 on the inferred date
  - approval/confirmation state
- Handles Confirm:
  - creates exactly one in-memory reminder;
  - uses normalized task;
  - completes pending workflow.
- Handles Cancel:
  - cancels pending workflow;
  - creates no reminder;
  - duplicate cancel is safe.
- Handles unsupported/low-confidence messages without tool calls.

Acceptance test result:
- `python3 -m pytest tests/acceptance -q`: 7 passed, 7 xfailed.

Passing:
- contract coverage;
- internal state leak guard;
- messy Finglish reminder normalization;
- reminder follow-up resume;
- confirm reminder;
- cancel pending reminder;
- unsupported/low-confidence tool-call guard.

Still xfailed:
- reminder action buttons;
- casual Finglish/Persian conversation;
- reply context;
- memory query selection;
- save note selection.

Validation:
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

Current runtime status:
- `JobHunterAgent` was not removed or replaced.
- Telegram/live bot was not connected to DonnaGraph.
- No server deployment occurred.

Recommended next phase:
- Phase C should migrate reminder action buttons into DonnaGraph first, then replace the in-memory reminder creation path with controlled `CreateReminderTool` execution behind the graph tool-execution node.

## Donna Agent Loop Phase A Acceptance Tests

Status: done locally; not deployed.

Purpose:
- Stop patching product symptoms one by one.
- Define the expected DonnaGraph behavior before implementing the runtime rewrite.
- Preserve the current live beta runtime while creating a concrete Phase B contract.

Files added:
- `docs/DONNA_AGENT_LOOP_ACCEPTANCE_CRITERIA.md`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`

Acceptance test result:
- `python3 -m pytest tests/acceptance -q`: 2 passed, 12 xfailed.

The 2 passing tests verify:
- the required Phase A scenario list is represented;
- the internal state leak guard covers the required forbidden terms and raw callback prefixes.

The 12 xfailed tests are pending Phase B and cover:
- messy Finglish reminder normalization;
- follow-up time resume;
- confirm reminder;
- cancel pending reminder and duplicate cancel;
- reminder action buttons;
- casual Finglish/Persian conversation;
- reply context;
- memory query selection;
- save note selection;
- unsupported/low-confidence requests not calling tools.

Validation:
- `python3 scripts/run_all_debug_checks.py`: passed.
- `python3 scripts/secret_scan.py`: passed.

Phase B should implement first:
- `app.graphs.donna_graph`;
- `DonnaGraphState`;
- `create_donna_graph_test_harness(now_local: str)`;
- graph nodes for input normalization, context retrieval, planning, clarification, approval, tool execution, observation, final response, and persistence;
- enough skeleton behavior to start converting acceptance xfails into real passing tests.

## Live Beta Callback Router Registration Fix

Status: done and deployed.

Root cause:
- Inline Confirm/Cancel `callback_data` values matched the callback filter.
- `telegram_callbacks.router` was not registered with the aiogram `Dispatcher`.
- Aiogram therefore dropped `CallbackQuery` updates and button taps appeared to do nothing.

Fix:
- `app/transport/telegram_app.py` now registers both message and callback routers in `TelegramApp.register_handlers()`.
- Dispatcher kwargs are injected once and shared by both routers.
- Handler registration remains idempotent.

Regression test:
- `tests/transport/test_telegram_app.py` now verifies:
  - message router is present in `app.dp.sub_routers`;
  - callback router is present in `app.dp.sub_routers`;
  - dispatcher kwargs are injected;
  - a second `register_handlers()` call does not duplicate routers.

Validation:
- Local targeted callback tests passed, 9 tests.
- Local broader transport/agent/e2e suite passed, 58 tests.
- Local `scripts/run_all_debug_checks.py` passed.
- Local `scripts/secret_scan.py` passed.
- Server `scripts/secret_scan.py` passed.
- Server `scripts/run_all_debug_checks.py` passed.
- Server-side router assertion:
  - `MESSAGE_ROUTER_REGISTERED=True`
  - `CALLBACK_ROUTER_REGISTERED=True`
  - `ROUTER_COUNT=2`
  - `IDEMPOTENT=True`

Deployment:
- Rsynced code to `/home/ubuntu/JobHuntingAiSecretaryV3`.
- Did not overwrite server `.env`.
- Cleared server `__pycache__`.
- Restarted `jobhunter-ai-v3.service`.
- Service is active with exactly one V3 poller.
- Fresh logs show polling startup and webhook cleanup without secrets.

Manual retest checklist:
1. Send `Mishe yadam bendazi ke farda ba Sasan beram bashgah?`
2. Donna should show Confirm/Cancel buttons.
3. Press Confirm.
   - Expected: callback is handled, spinner stops, reminder is created or confirmation message appears.
4. Start another reminder.
5. Press Cancel.
   - Expected: callback is handled, spinner stops, Donna replies `Done - I won't set that reminder.`

## Live Beta Deployment Recovery - Accidental Rsync

Status: recovered and validated.

What happened:
- A scoped deployment command accidentally used `rsync --relative ... ./`.
- This copied more than intended into `/home/ubuntu/JobHuntingAiSecretaryV3`.
- The server `.env` was overwritten and had `0644` permissions.
- The overwritten `.env` was missing `TELEGRAM_AGENT_TIMEOUT_SECONDS`.
- The server `.venv` was overwritten by a macOS virtualenv and had a broken Python symlink.

Recovery:
- Service was still running before restart, so the correct environment was recovered from the running process.
- Recovered env was written to `.env.recovered.from.running.process` without printing secrets.
- `.env` was restored from the recovered file and set to `0600`.
- All required env keys were verified by key name only.
- Removed only `/home/ubuntu/JobHuntingAiSecretaryV3/.venv`.
- Recreated `.venv` on Ubuntu with Python `3.10.12`.
- Installed project test extras with `pip install -e ".[test]"`, including pytest, pytest-asyncio, and pytest-cov.

Validation:
- Server `python3 scripts/secret_scan.py` passed.
- Server `python3 scripts/run_all_debug_checks.py` passed.
- Cache was cleared after validation.
- `jobhunter-ai-v3.service` was restarted only after validation passed.
- Service is active after restart.
- Exact V3 poller process count is `1`.
- Old V1/V2 process count is `0`.
- Recent logs contain no known secrets from `.env`.
- `.env` is `0600`.
- `.venv` is Linux-created and points to `/usr/bin/python3`.

Future deploy rule:
- Never use `rsync --relative ... ./` for scoped deploys.
- Use a full sync with explicit excludes or scoped file sync without trailing `./`.

## Donna Reasoning Planner Live Beta Fix

Status: deployed and validated.

Root cause:
- Donna was routing correctly but not planning intelligently enough before workflow execution.
- The create-reminder path saved raw user text as the task.
- Pending reminder rows did not preserve normalized task/date metadata.
- Reminder action callbacks could still hit generic clarification behavior.

Implementation:
- Added `app/ai/donna_planner.py`.
- Planner returns a controlled Pydantic `DonnaPlan`.
- Planner may use structured LLM output when configured, with deterministic fallback.
- Planner does not call tools or write the database.
- `JobHunterAgent` applies the plan before allowlisted dispatch.
- Reminder graph/tool input now receives normalized task/datetime.
- Pending clarification metadata stores normalized task, date, missing fields, language, and prompts.
- `11:30 sobh` now parses as 11:30, preserving minutes.
- Mark Done, Cancel Reminder, and Edit Time callback paths return natural outcomes.

Validation:
- Local `python3 -m pytest tests/ai tests/agent tests/e2e tests/transport tests/utils -q` passed, 77 tests.
- Local `python3 scripts/run_all_debug_checks.py` passed.
- Local `python3 scripts/secret_scan.py` passed.
- Server targeted planner/callback/reminder e2e tests passed, 17 tests.
- Server broader `tests/ai tests/agent tests/e2e tests/transport tests/utils` passed, 77 tests.
- Server `python3 scripts/run_all_debug_checks.py` passed.
- Server `python3 scripts/secret_scan.py` passed.

Deployment:
- Copied exact changed code/test/doc files only.
- Did not copy `.env`.
- Did not copy `.venv`.
- Removed macOS `._*` sidecar artifacts created by tar before final validation.
- Cleared server `__pycache__` after validation.
- Restarted `jobhunter-ai-v3.service` only after server checks passed.
- Service is active after restart.
- Exact V3 poller process count is `1`.
- Old V1/V2 process count is `0`.
- `.env` remains `0600`.
- Recent logs contain no known secrets.

Manual retest:
1. `Salam`
2. `Khoobi?`
3. `mishe farda yadam bendazi ke ba sasan beram bashgah`
4. `11:30 sobh`
5. Confirm; saved task should be normalized to `Go to the gym with Sasan` or similarly clean.
6. Press Mark Done.
7. Create another reminder and press Cancel Reminder.
8. No raw `Needs clarification` or `missing_` codes should appear.
