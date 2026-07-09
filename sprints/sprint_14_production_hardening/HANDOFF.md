# Sprint 14 - Handoff

## TASK 071 Current State

TASK 071 is complete locally. Do not start TASK 072 unless the user explicitly asks.

## Completed This Pass
- Performed the requested pre-coding repository reconstruction from control files, sprint files, handoff files, and git state.
- Attempted the Ubuntu old-runtime interference check before local V3 work. SSH authentication failed, so server state remains unknown and unchanged.
- Fixed `debug_e2e_read_memory.py` returning `Needs clarification`:
  - `JobHunterAgent._handle_read_memory` now passes fresh read targets through `tool_input.target_company_hint`.
  - read-memory answer composition now renders `role_title` and structured facts.
  - the read-memory debug script formats `CardPayload` output before assertions.
- Refactored the remaining inventory tools to consistently receive and call `session_factory` per request.
- Updated `app/main.py` to use `get_session_factory(config.database_url)` and `dispose_engine()`.
- Added `tests/tools/test_request_scoped_sessions.py` to prove concurrent inventory requests get separate `AsyncSession` objects.
- Fixed TASK 071-adjacent debug/test contract drift surfaced by the required full debug run:
  - added `AgentResult.metadata`;
  - fixed reminder callback parsing;
  - returned structured reminder action cards instead of calling removed `.to_html()`;
  - carried reminder timestamps/job ids through reminder graph results;
  - rendered card payloads in debug scripts/tests;
  - updated stale `ReminderRepository.create_reminder(...)` calls;
  - persisted `reply_company` in `BaseGraphState` so reply context survives checkpoint resume;
  - added simple `tomorrow at <hour>` parsing needed by reminder E2E scripts;
  - included timezone abbreviation in reminder card time text.

## Server Interference Check
- Command attempted: SSH to `ubuntu@<OLD_SERVER_IP>` with `<SSH_KEY_PATH>`.
- Result: `Permission denied (publickey)`.
- Local key check: key file exists, is readable, and has `0600` permissions.
- Token/database comparison result: `unknown`.
- Action taken: none. No server services, containers, files, firewall/security groups, or deployments were modified.

## Server Interference Check — Corrected IP
- Command used: SSH to `ubuntu@<SERVER_IP>` with `<SSH_KEY_PATH>`.
- Running matching process found: `/home/ubuntu/JobHuntingAiSecretary/.venv/bin/python -m app.main`.
- Running matching service found: `jobhunter-ai.service`.
- Docker containers: none listed by `docker ps`; Docker env comparison result was `unknown`.
- Matching project folders found under `/home/ubuntu/JobHuntingAi` and `/home/ubuntu/JobHuntingAiSecretary`.
- Process environment comparison for the running JobHuntingAiSecretary runtime:
  - token: different token
  - database: different database
- Matching systemd service environment comparison:
  - `jobhunter-ai.service`: token not found, database not found
  - `postgresql@14-main.service`: token not found, database not found
- Result: no runtime was clearly using the same local V3 Telegram Bot Token or same local V3 `DATABASE_URL`.
- Action taken: none. No process, service, container, deployment, firewall/security group, or file was changed.

## Files Changed This Pass
- `app/agent/jobhunter_agent.py`
- `app/agent/result.py`
- `app/graphs/base.py`
- `app/graphs/reminder_graph.py`
- `app/main.py`
- `app/presentation/reminder_cards.py`
- `app/tools/list_inventory.py`
- `app/utils/dates.py`
- `scripts/debug_e2e_mark_done.py`
- `scripts/debug_e2e_read_memory.py`
- `scripts/debug_e2e_reminder_create.py`
- `scripts/debug_e2e_reply_context.py`
- `tests/e2e/test_read_memory_e2e.py`
- `tests/e2e/test_reply_context_e2e.py`
- `tests/tools/test_request_scoped_sessions.py`
- `sprints/sprint_14_production_hardening/STATUS.md`
- `sprints/sprint_14_production_hardening/HANDOFF.md`

## Tests Run
- `source .venv/bin/activate && python3 scripts/debug_e2e_read_memory.py` - passed.
- `source .venv/bin/activate && python3 scripts/debug_e2e_reminder_create.py` - passed.
- `source .venv/bin/activate && python3 scripts/debug_e2e_mark_done.py` - passed.
- `source .venv/bin/activate && python3 scripts/debug_e2e_reply_context.py` - passed.
- `source .venv/bin/activate && pytest tests/tools/test_request_scoped_sessions.py tests/tools/test_list_inventory.py tests/e2e/test_read_memory_e2e.py tests/e2e/test_reply_context_e2e.py -q` - passed, 5 tests.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

## Tests Not Run
- No production/real Telegram validation was run.

## Known Risks
- Docker environment comparison on the corrected server is `unknown`, but `docker ps` listed no running containers.
- The worktree was already very dirty, with many unrelated modified/untracked files and unrelated sibling-project changes.
- `.env.example` appears in the pre-existing git diff with secret-like values. The final `secret_scan` passed, but this file should still be reviewed before any commit or release.
- `sprints/sprint_14_production_hardening/TASK_071_REQUEST_SCOPED_DB_SESSIONS.md` is empty in the repository.

## TASK 071 Next Exact Step
TASK 071 was followed by TASK 072 after explicit user instruction. The corrected-IP check found the running server JobHuntingAiSecretary process uses a different token and different database than local V3.

## TASK 072 Current State

TASK 072 is complete locally. Do not start TASK 073 unless the user explicitly asks.

## TASK 072 Completed
- Hardened `AgentRouter` with an explicit allowed intent set:
  - `save_note`
  - `read_memory`
  - `create_reminder`
  - `reminder_action`
  - `list_inventory`
  - `unsupported`
- Router validation now maps `unknown` and arbitrary/malicious intent strings to `unsupported`.
- Router prompt now includes `list_inventory` and `unsupported`.
- Hardened `JobHunterAgent` dispatch with explicit allowlist validation before any branch can execute.
- Low-confidence routes return a safe clarification and do not execute tools.
- Unsupported, unknown, and malicious/random routes return an unsupported response and do not execute tools.
- Added explicit `list_inventory` dispatch through the known `ListOpenApplicationsTool`.
- Wired `ListOpenApplicationsTool` into `app/main.py`.
- Removed the unsafe callback fallback where unknown reminder callback action codes defaulted to `mark_done`.
- Kept the controlled architecture: no ReAct, no dynamic tool invention, no V1 fallback, no Telegram-handler business logic, and no direct DB writes from Telegram handlers.

## TASK 072 Files Changed
- `app/agent/jobhunter_agent.py`
- `app/ai/router.py`
- `app/main.py`
- `tests/agent/test_agent_dispatch_hardening.py`
- `tests/ai/test_router_hardening.py`
- `sprints/CURRENT_TASK.md`
- `sprints/sprint_14_production_hardening/STATUS.md`
- `sprints/sprint_14_production_hardening/HANDOFF.md`
- `sprints/sprint_14_production_hardening/TASK_072_PRODUCTION_AGENT_DISPATCH_HARDENING.md`

## TASK 072 Tests Run
- `source .venv/bin/activate && python3 -m pytest tests/agent tests/ai -q` - passed, 23 tests.
- `source .venv/bin/activate && python3 scripts/debug_llm_router.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

## TASK 072 Tests Not Run
- No production/real Telegram validation was run.

## TASK 072 Known Risks
- The broader worktree remains dirty with unrelated existing changes.
- Real Telegram production validation still depends on the user explicitly asking to proceed.

## TASK 072 Next Exact Step
Wait for explicit instruction before starting TASK 073 or any real Telegram/production validation.

## TASK 073 Current State

TASK 073 is complete locally. Do not start TASK 074 unless the user explicitly asks.

## TASK 073 Completed
- Added `tests/e2e/test_concurrency_multi_message.py` with deterministic local concurrency tests using `asyncio.gather`.
- Used file-backed SQLite plus real SQLAlchemy `async_sessionmaker` for DB-backed concurrency coverage.
- Covered required TASK 073 scenarios:
  - two save-note requests at the same time;
  - two create-reminder requests at the same time;
  - save-note and read-memory in parallel;
  - reminder create and reminder-action in parallel;
  - duplicate callback while the first action is still running;
  - one failed request does not poison another request/session;
  - two different users/chats do not leak active context;
  - same user with different explicit companies respects explicit company over active context;
  - concurrent unsupported/low-confidence requests do not call tools;
  - concurrent DB writes use independent sessions.
- Found a real duplicate callback race where concurrent identical reminder actions could create two durable action-history rows.
- Fixed the race by making `durable_action_history.idempotency_key` unique and handling concurrent duplicate insert collisions in `ActionHistoryService.start_action`.
- Added migration `app/db/migrations/versions/02_unique_action_idempotency.py`.
- Updated the initial schema migration so fresh databases also create a unique idempotency index.

## TASK 073 Files Changed
- `app/db/models.py`
- `app/db/migrations/versions/001_initial_schema.py`
- `app/db/migrations/versions/02_unique_action_idempotency.py`
- `app/memory/action_history.py`
- `tests/e2e/test_concurrency_multi_message.py`
- `sprints/CURRENT_TASK.md`
- `sprints/sprint_14_production_hardening/STATUS.md`
- `sprints/sprint_14_production_hardening/HANDOFF.md`
- `sprints/sprint_14_production_hardening/TASK_073_CONCURRENCY_AND_MULTI_MESSAGE_TESTS.md`

## TASK 073 Tests Run
- `source .venv/bin/activate && python3 -m pytest tests/tools/test_request_scoped_sessions.py -q` - passed, 1 test.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_concurrency_multi_message.py -q` - passed, 9 tests.
- `source .venv/bin/activate && python3 -m pytest tests/agent tests/ai -q` - passed, 23 tests.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

## TASK 073 Tests Not Run
- No production/real Telegram validation was run.

## TASK 073 Known Risks
- The broader worktree remains dirty with unrelated existing changes.
- Existing live databases need the new unique idempotency migration applied before relying on this guarantee outside local `create_all` tests.

## TASK 073 Next Exact Step
Wait for explicit instruction before starting TASK 074 or production/real Telegram validation.

## TASK 074 Current State

TASK 074 is complete locally. Do not start TASK 075 unless the user explicitly asks.

## TASK 074 Completed
- Hardened real Telegram polling startup and message handling while preserving transport-only Telegram handlers.
- Added `TelegramApp.validate_runtime_config()`:
  - requires a token before polling;
  - requires at least one allowed Telegram user ID;
  - requires a positive agent timeout.
- Added a per-instance polling guard so `start_polling()` rejects a second concurrent start on the same `TelegramApp`.
- Made handler registration idempotent to avoid accidental duplicate router inclusion.
- Startup log now reports polling mode, allowed-user count, and one-poller requirement without printing secrets.
- Webhook cleanup before polling remains explicit with `drop_pending_updates=True` and safe logging.
- Unauthorized text messages and callbacks return before calling `JobHunterAgent`.
- Text and callback handlers wrap agent execution with `asyncio.wait_for`.
- Handler timeouts and exceptions produce safe user-facing responses and avoid raw exception text in logs.
- Shutdown closes the Telegram bot session defensively.
- Added optional `TELEGRAM_AGENT_TIMEOUT_SECONDS` with default `30`.
- Updated `app/main.py` to pass timeout config into `TelegramApp` and keep DB engine disposal in `finally`.
- Updated `docs/PRODUCTION_RUNBOOK.md`:
  - one poller rule;
  - webhook versus polling note;
  - stop/start systemd guidance;
  - unauthorized user behavior;
  - graceful shutdown expectations;
  - timeout guard;
  - no secrets in logs.

## TASK 074 Files Changed
- `app/config.py`
- `app/main.py`
- `app/transport/telegram_app.py`
- `app/transport/telegram_callbacks.py`
- `app/transport/telegram_handlers.py`
- `docs/PRODUCTION_RUNBOOK.md`
- `tests/transport/test_telegram_app.py`
- `tests/transport/test_telegram_callbacks.py`
- `tests/transport/test_telegram_guards.py`
- `tests/transport/test_telegram_handlers.py`
- `tests/transport/test_telegram_resilience.py`
- `sprints/CURRENT_TASK.md`
- `sprints/sprint_14_production_hardening/STATUS.md`
- `sprints/sprint_14_production_hardening/HANDOFF.md`
- `sprints/sprint_14_production_hardening/TASK_074_TELEGRAM_POLLING_PRODUCTION_GUARDS.md`

## TASK 074 Tests Run
- `source .venv/bin/activate && python3 -m pytest tests/transport -q` - passed, 25 tests.
- `source .venv/bin/activate && python3 -m pytest tests/agent tests/ai -q` - passed, 23 tests.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_concurrency_multi_message.py -q` - passed, 9 tests.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

## TASK 074 Tests Not Run
- Real Telegram polling was not started.
- No production/server process was stopped or modified.

## TASK 074 Known Risks
- One-poller protection is enforced per `TelegramApp` process and documented operationally for multi-process deployments. Preventing duplicate pollers across different machines/processes still requires operational discipline or a future distributed lock.
- Existing live deployments must be restarted after this code is deployed to pick up the new guards.

## TASK 074 Next Exact Step
Wait for explicit instruction before starting TASK 075 or any real Telegram/production validation.

## TASK 075 Current State

TASK 075 is complete locally. Do not start TASK 076 unless the user explicitly asks.

## TASK 075 Completed
- Hardened runtime failure recovery while preserving the controlled Agent architecture.
- Added a safe router failure boundary in `JobHunterAgent.handle` so router exceptions return a safe failure/clarification result and do not execute tools or graphs.
- Kept `AgentRouter` fail-closed: LLM/router exceptions return `unsupported` with `0.0` confidence and log only a generic safe message.
- Removed raw backend exception and traceback logging from:
  - `AgentResult.from_error`;
  - `AgentRouter.route_async`;
  - `WorkflowRunner.start`;
  - `WorkflowRunner.resume`;
  - `TelegramDelivery.deliver`.
- Expanded `sanitize_string()` to redact:
  - Telegram-token-shaped values;
  - Gemini-key-shaped values;
  - database URLs with credentials;
  - common secret key-value strings;
  - traceback-shaped text.
- Hardened DB write recovery in:
  - `SaveApplicationNoteTool`;
  - `CreateReminderTool`;
  - `ReminderActionTool`.
- Mid-flow business write failures now roll back partial business rows instead of committing half-written job/reminder/raw-input state.
- Failed durable action-history rows are marked failed in a fresh transaction after rollback, with sanitized failure summaries.
- Telegram send/delete failures are logged safely and do not crash delivery flow.
- LangGraph/checkpoint-like failures return safe error state without raw backend details.
- LLM Gemini fallback construction is covered with deterministic fake clients; no real Gemini calls are needed for the new tests.
- No ReAct, dynamic tool invention, V1 fallback, Telegram-handler business logic, direct Telegram-handler DB writes, or real polling were added.

## TASK 075 Files Changed
- `app/agent/jobhunter_agent.py`
- `app/agent/result.py`
- `app/ai/router.py`
- `app/graphs/workflow_runner.py`
- `app/tools/create_reminder.py`
- `app/tools/reminder_actions.py`
- `app/tools/save_application_note.py`
- `app/transport/telegram_delivery.py`
- `app/utils/sanitization.py`
- `tests/agent/test_failure_recovery.py`
- `tests/graphs/test_checkpoint_failure_recovery.py`
- `tests/runtime/test_failure_recovery.py`
- `tests/transport/test_telegram_failure_recovery.py`
- `sprints/CURRENT_TASK.md`
- `sprints/sprint_14_production_hardening/STATUS.md`
- `sprints/sprint_14_production_hardening/HANDOFF.md`
- `sprints/sprint_14_production_hardening/TASK_075_RUNTIME_FAILURE_RECOVERY.md`

## TASK 075 Tests Run
- `source .venv/bin/activate && python3 -m pytest tests/runtime/test_failure_recovery.py tests/agent/test_failure_recovery.py tests/graphs/test_checkpoint_failure_recovery.py tests/transport/test_telegram_failure_recovery.py -q` - passed, 9 tests.
- `source .venv/bin/activate && python3 -m pytest tests/runtime tests/agent tests/transport tests/graphs -q` - passed, 70 tests, 3 skipped.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_concurrency_multi_message.py -q` - passed, 9 tests.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

## TASK 075 Tests Not Run
- Real Telegram polling was not started.
- No production/server process was stopped or modified.

## TASK 075 Known Risks
- Durable action-history failure marking now occurs in a fresh transaction after business rollback. This preserves a sanitized failed action record while preventing partial business writes.
- The broader worktree remains dirty with unrelated existing changes and sibling-project files. Review scope carefully before any commit.
- Real production Telegram/runtime validation still requires explicit instruction.

## TASK 075 Next Exact Step
Wait for explicit instruction before starting TASK 076 or any real Telegram/production validation.

## TASK 076 Current State

TASK 076 is complete. Sprint 15 has not been started.

## TASK 076 Completed
- Performed a final production readiness review for V3.
- Created `docs/PRODUCTION_READINESS_REPORT.md`.
- Audited the project against the locked V3 architecture:
  - no V1 runtime fallback found in `app/`;
  - Telegram handlers remain transport-only;
  - `JobHunterAgent` owns orchestration;
  - `ToolRegistry` remains controlled and rejects unknown tools;
  - no unbounded ReAct loop found.
- Reviewed database readiness:
  - request-scoped session tests exist and pass through the final debug suite;
  - idempotency is backed by durable action history and unique idempotency keys;
  - migration chain exists through the pgvector and unique-idempotency migrations.
- Reviewed LangGraph readiness:
  - checkpoint and interrupt/resume debug checks pass;
  - failure recovery tests cover checkpoint-like failure behavior;
  - duplicate/partial write recovery is covered locally.
- Reviewed Telegram readiness:
  - one-poller rule is documented;
  - unauthorized users are blocked before agent execution;
  - handler timeout and safe exception behavior are implemented;
  - shutdown closes the bot session defensively.
- Reviewed Gemini readiness:
  - current runtime supports Gemini through `GEMINI_API_KEY_*` rotation;
  - LangChain fallback chaining is covered by deterministic tests;
  - router failures fail closed.
- Reviewed security and testing:
  - secret scan passed;
  - logs/user-facing failures are sanitized at key boundaries;
  - routing, concurrency, reminders, read memory, save note, runtime failures, transport, and production guards are covered by tests.
- Final readiness verdict: **BETA READY**.

## TASK 076 Files Changed
- `docs/PRODUCTION_READINESS_REPORT.md`
- `sprints/CURRENT_TASK.md`
- `sprints/sprint_14_production_hardening/STATUS.md`
- `sprints/sprint_14_production_hardening/HANDOFF.md`
- `sprints/sprint_14_production_hardening/TASK_076_FINAL_PRODUCTION_READINESS_REVIEW.md`

## TASK 076 Tests Run
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.

## TASK 076 Tests Not Run
- Real long-running Telegram polling was not started.
- No production/server process was stopped or modified.
- No Sprint 15 work was started.

## TASK 076 Remaining Risks
- Real production polling has not been proven in a long-running deployment during this task.
- One-poller protection is per process and operationally documented; there is no distributed singleton lock yet.
- Production/staging migration rehearsal from empty database to head should be done before deployment.
- Runtime configuration documentation has generic provider examples that do not match the current Gemini-only implementation.
- The broader worktree remains dirty with unrelated/sibling-project changes and needs release-scope cleanup.

## TASK 076 Next Exact Step
Wait for explicit instruction before starting Sprint 15.
