# Sprint 17 Handoff

## Current State

Sprint 17 is the launch-readiness sprint.

Sprint 16 ended with verdict `LOCAL LANGGRAPH READY`.

Current state:

- DonnaGraph is a real compiled LangGraph `StateGraph`.
- DonnaGraph local acceptance tests pass.
- DonnaGraph DB-backed local tests pass.
- `JobHunterAgent` has a DonnaGraph adapter behind `USE_DONNA_GRAPH`.
- `USE_DONNA_GRAPH=false` remains the code/config default, but the live beta server is currently explicitly configured with `USE_DONNA_GRAPH=true`.
- Live Telegram is wired to DonnaGraph through the feature flag.
- Server deployment, Python 3.11 runtime migration, controlled enablement, live beta testing, and rollback verification have all been performed in Sprint 17.
- TASK 001 is complete.
- TASK 002 is complete.
- TASK 003 is complete.
- TASK 004 is complete.
- TASK 005 is complete.
- TASK 006 is complete.
- TASK 007 is complete.
- TASK 008 is complete.
- TASK 009 is complete.
- Final Sprint 17 verdict: `LIVE BETA READY`.

## TASK 001 Official Docs Review

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`

Key findings:

- Interrupts require a checkpointer and stable `configurable.thread_id`.
- Resume must reuse the same thread id and pass `Command(resume=...)`.
- Interrupt payloads must be JSON-serializable.
- Code before `interrupt(...)` can run again on resume, so side effects before interrupts must be idempotent.
- Production should use a durable checkpointer rather than memory-only checkpointing.

## TASK 001 Result

- Added `tests/e2e/test_donna_graph_native_interrupts_py311.py`.
- The test skips on Python < 3.11.
- External venv used: `/tmp/ai-secretary-py311-venv`.
- Accepted Python 3.11 validation used current project versions:
  - Python 3.11.15
  - LangChain 0.3.30
  - LangGraph 0.6.11
  - Pydantic 2.11.10
- Native missing-time interrupt emitted correctly.
- Follow-up time resumed the same graph thread with `Command(resume=...)`.
- Native reminder confirmation interrupt emitted correctly.
- Confirm callback resumed approval and created exactly one reminder.
- Duplicate confirm remained safe.

## TASK 001 Validation

- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_native_interrupts_py311.py -q` - passed as expected with 1 skipped on Python 3.9.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed, no secrets detected.
- `source /tmp/ai-secretary-py311-venv/bin/activate && python -m pytest tests/e2e/test_donna_graph_native_interrupts_py311.py -q` - passed, 1 passed on Python 3.11.15 with current project LangChain/LangGraph versions.

## Important Note

The first temporary Python 3.11 install resolved newer LangChain/LangGraph packages because project dependencies are not pinned in `pyproject.toml`. The venv was explicitly pinned back to current project versions before the accepted validation run.

## Mandatory Rule For Next Agent

Before executing any Sprint 17 task:

1. Perform real-time web review of official LangChain/LangGraph docs relevant to the task.
2. Use official docs only for framework behavior.
3. Record reviewed URLs and findings.
4. Then inspect local code.
5. Then implement the smallest safe change.

## Safety Rules

- Do not deploy unless the current task explicitly authorizes deployment.
- Do not change server state unless the current task explicitly authorizes it.
- Do not print secrets.
- Do not print `.env`.
- Do not wire live Telegram to DonnaGraph before the explicit rollout task.
- Do not enable `USE_DONNA_GRAPH` by default.
- Do not add ReAct.
- Do not add dynamic tool invention.
- Do not add V1 fallback.
- Do not weaken tests.

## TASK 002 Official Docs Review

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`

Key findings:

- Production interrupt/resume requires a durable checkpointer.
- `InMemorySaver` / `MemorySaver` are not restart-safe.
- Persistent saver thread IDs must stay under 255 characters.
- Resume must reuse the same `configurable.thread_id`.

## TASK 002 Result

- `JobHunterAgent` now accepts `donna_graph_checkpointer`.
- DonnaGraph adapter passes injected checkpointer to the DonnaGraph harness.
- `app/main.py` passes the existing process LangGraph checkpointer into `JobHunterAgent`.
- Added adapter test proving checkpointer injection.
- Added DonnaGraph checkpoint test proving thread IDs stay within persistent saver length limits.

## TASK 002 Validation

- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_checkpoint_interrupts.py -q` - passed, 3 passed.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_persistence.py -q` - passed, 3 passed.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 8 passed.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed, no secrets detected.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed, all debug checks passed.

## TASK 003 Official Docs Review

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langchain/agents`

The requested deployment URL was not available at the expected path, so current official persistence and interrupts docs were used for runtime requirements.

Key findings:

- Production interrupt/resume requires durable persistence.
- Stable `configurable.thread_id` is the resume cursor.
- Runtime must execute the validated interrupt/resume path.

## TASK 003 Result

- Server runtime inspected safely.
- Live `jobhunter-ai-v3.service` is active.
- Running V3 venv uses Python 3.10.12.
- Server `/usr/bin/python3.11` is Python 3.11.0rc1, not a stable Python 3.11 release.
- Ubuntu package candidate for `python3.11` / `python3.11-venv` is also `3.11.0~rc1-1~22.04`.
- No user-space Python manager is installed.
- Server `.env` exists with `0600` permissions.
- `USE_DONNA_GRAPH` is not set in server `.env`.
- No deployment or service restart was performed.

## TASK 003 Launch Blocker

Server runtime is not aligned with the accepted Python 3.11.15 native DonnaGraph interrupt validation path.

Before live DonnaGraph launch, do one of:

1. install/use a stable Python 3.11+ service runtime; or
2. explicitly validate and accept the Python 3.10 compatibility path for live beta.

## TASK 003 Validation

- Safe server runtime inspection completed.
- No secrets or `.env` values printed.
- No service restart performed.
- No deployment performed.

## Recommended Execution Order

Sprint 17 is complete. Do not start Sprint 18 automatically.

Recommended next work, if the user authorizes a new sprint:

1. Fix planner context bias around stale pending workflows.
2. Wire live reminder action buttons into DonnaGraph-created reminder cards or explicitly remove that product expectation.
3. Classify or fix the 11 pre-existing unrelated full-suite failures.
4. Pin/lock framework dependencies for repeatable server deployments.
5. Add stronger production observability and trace-review guidance.

## TASK 004 Official Docs Review

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`

Key findings:

- LangChain agents are model plus harness; the harness owns model context, tools, middleware, guardrails, and steering.
- LangGraph launch wiring must preserve explicit state, nodes, conditional transitions, compiled graph invocation, and checkpointer-backed `thread_id` continuity.
- Interrupt/resume safety depends on durable checkpointing and idempotent side effects.

## TASK 004 Result

- Verified `USE_DONNA_GRAPH=false` remains default.
- Verified `app/main.py` passes the process LangGraph checkpointer into `JobHunterAgent`.
- Verified `JobHunterAgent` passes the injected checkpointer into DonnaGraph only when the feature flag is enabled.
- Verified Telegram handlers remain transport-only; no handler code was changed.
- Updated `docs/RUNTIME_CONFIGURATION.md` with `USE_DONNA_GRAPH`, `TELEGRAM_AGENT_TIMEOUT_SECONDS`, and durable checkpointer guidance.
- Updated `docs/PRODUCTION_RUNBOOK.md` with the actual `jobhunter-ai-v3.service` name and DonnaGraph rollout/rollback instructions.
- Updated `docs/DONNA_LANGGRAPH_ROLLOUT_READINESS.md` so checkpointer injection is recorded as wired while server validation remains pending.
- No deployment was performed.

## TASK 004 Validation

- `source .venv/bin/activate && python3 -m pytest tests/agent tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 31 passed.
- `source .venv/bin/activate && python3 -m pytest tests/transport -q` - passed, 23 passed.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

## Next Task

No Sprint 17 task remains.

Important ongoing constraints:

- Do not print or overwrite `.env`.
- Keep one Telegram poller.
- Preserve `.env` and PostgreSQL data.
- Be ready to rollback with `USE_DONNA_GRAPH=false` and a single service restart.
- If validation fails, stop and report a sanitized failure.

## TASK 005 Official Docs Review

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langgraph/deploy`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langchain/agents`

Key findings:

- The requested deployment URL moved; the official current page is `/oss/python/langgraph/deploy`.
- LangSmith Cloud handles managed infrastructure and persistent state for hosted LangGraph agents, but this project is self-managed through systemd.
- Self-managed deployment must preserve project-specific gates: protected `.env`, one poller, explicit validation before restart, and reversible feature flags.
- Production persistence still requires a durable checkpointer; memory-only checkpointing does not survive restarts.

## TASK 005 Result

- Performed server preflight without printing secrets.
- Confirmed server `.env` existed with `0600` permissions.
- Confirmed `USE_DONNA_GRAPH` was not set.
- Confirmed one active V3 service and no old V1/V2 job runtime.
- First rsync command failed before connecting due SSH key path quoting; no server files were touched.
- Successful deploy used full project sync with explicit excludes and no `--relative`.
- Preserved `.env`, `.env.*`, and `.venv`.
- Installed server package with `python -m pip install -e ".[test]"`.
- Ran `alembic upgrade head`.
- Ran server validation with `USE_DONNA_GRAPH=false`.
- Cleared project `__pycache__` directories.
- Restarted only `jobhunter-ai-v3.service` after validation passed.
- Final service state: active, MainPID `85055`, V3 poller count `1`, old V1/V2 process count `0`.
- Running process `USE_DONNA_GRAPH`: not set.
- Recent log secret-pattern hits: `0`.
- No rollback needed.

## TASK 005 Validation

Local:

- `source .venv/bin/activate && python3 -m pytest tests/agent tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 31 passed.
- `source .venv/bin/activate && python3 -m pytest tests/transport -q` - passed, 23 passed.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

Server:

- `python3 scripts/secret_scan.py` - passed.
- `USE_DONNA_GRAPH=false python3 scripts/run_all_debug_checks.py` - passed.
- `jobhunter-ai-v3.service` active after restart.

## TASK 005 Remaining Notes

- Server runtime remains Python `3.10.12`.
- Accepted native DonnaGraph interrupt validation remains Python `3.11.15`.
- Server dependency versions are newer than local because project framework dependencies are unpinned.

## TASK 006 Official Docs Review

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/langsmith/observability`

Key findings:

- Interrupts require a checkpointer and stable `configurable.thread_id`.
- Resume must reuse the same thread id and pass `Command(resume=...)`.
- Interrupt payloads must be JSON-serializable.
- Side effects before interrupts must be idempotent because interrupted nodes resume from the start.
- Production continuity requires durable checkpointing.
- Observability should eventually use LangSmith traces, but this task only checked deterministic server execution and log hygiene.

## TASK 006 Result

- Ran deterministic DonnaGraph tests on the server without restarting or changing the live service flag.
- Adapter tests used `USE_DONNA_GRAPH=true` only for the pytest process.
- Running service remained active with MainPID `85055`.
- Running service still has `USE_DONNA_GRAPH` not set.
- V3 poller count remained `1`.
- Old V1/V2 process count remained `0`.
- Recent log secret-pattern hits remained `0`.

## TASK 006 Validation

- `python3 -m pytest tests/acceptance -q` - passed, 15 passed.
- `python3 -m pytest tests/ai/test_donna_graph_controlled_planner.py tests/ai/test_donna_graph_guardrails.py -q` - passed, 7 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_db_tools.py tests/e2e/test_donna_graph_persistence.py tests/e2e/test_donna_graph_checkpoint_interrupts.py -q` - passed, 10 passed.
- `USE_DONNA_GRAPH=true python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 8 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_native_interrupts_py311.py -q` - skipped, 1 skipped because server Python is 3.10.12.
- `python3 scripts/secret_scan.py` - passed.

## TASK 006 Remaining Notes

Deterministic DonnaGraph behavior passes on the server, but server native interrupt validation did not run because the server uses Python 3.10.12. This remains the key gate before live enablement unless the project explicitly accepts the Python 3.10 compatibility path for beta.

## TASK 007 Official Docs Review

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langgraph/deploy`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/langsmith/observability`

Key findings:

- Official LangGraph deployment docs currently use `/oss/python/langgraph/deploy`.
- LangSmith Cloud handles stateful, long-running production agents when using managed deployment; this project is self-managed through systemd.
- Self-managed rollout must enforce durable persistence, stable thread IDs, restart safety, one poller, rollback, and log hygiene.
- Interrupts require durable checkpointing, stable `thread_id`, `Command(resume=...)`, JSON-serializable payloads, and idempotent side effects.
- Observability remains a launch-readiness gap; no LangSmith tracing config has been enabled.

## TASK 007 Blocker

Do not enable DonnaGraph yet.

The live server currently reports:

- Python `3.10.12`;
- `langchain` `1.3.11`;
- `langchain-google-genai` `4.2.7`;
- `pydantic` `2.13.4`;
- service active, MainPID `85055`;
- running service `USE_DONNA_GRAPH`: not set.

Accepted local native interrupt validation used Python `3.11.15`. Server native interrupt validation skipped under Python 3.10.12.

This violates the rollout precondition documented in `docs/RUNTIME_CONFIGURATION.md` and `docs/PRODUCTION_RUNBOOK.md`: server runtime alignment must be complete before setting `USE_DONNA_GRAPH=true`.

## TASK 007 Unblock Options

Choose one:

1. Install/use a stable Python 3.11+ service runtime on the server, rebuild the venv, rerun TASK 006 including native interrupt validation, then resume TASK 007.
2. Explicitly accept the Python 3.10 compatibility path for live beta despite the skipped native interrupt test, then resume TASK 007 with that risk documented.

No flag change, restart, or live DonnaGraph enablement was performed in TASK 007.

## TASK 008 Result

TASK 008 was completed after the handoff section above was originally written.

Live Telegram acceptance testing used dedicated test Telegram accounts and Telethon. DonnaGraph remained enabled after the task. Four live-only production bugs were found and fixed in `app/graphs/donna_graph.py`:

1. sync `get_state()` calls crashed under the real `AsyncPostgresSaver`;
2. plain dict buttons crashed the typed Telegram delivery layer;
3. `_clarification_node` failed to reuse `pending_id`;
4. `:` in workflow thread keys collided with Telegram callback parsing and broke live Confirm/Cancel.

Rollback was executed and verified: `USE_DONNA_GRAPH=false` -> restart -> safe default-path response -> `USE_DONNA_GRAPH=true` restored -> restart -> verified.

Final TASK 008 server state:

- service active;
- one V3 poller;
- old V1/V2 count `0`;
- `USE_DONNA_GRAPH=true`;
- `.env` `0600`;
- recent secret-pattern log hits `0`;
- DonnaGraph left enabled.

Open findings from TASK 008:

- planner context bias when stale pending workflow state exists;
- Mark Done / Cancel Reminder / Edit Time action buttons are not yet attached to DonnaGraph's live create-reminder confirmation card;
- stale terminal buttons are visually present but functionally safe;
- test data/pending rows accumulated during live beta testing and were left in place.

## TASK 009 Official Docs Review

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/overview`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/langsmith/observability`

Key findings:

- Agents are model plus harness; the harness owns context, tools, middleware, guardrails, steering, and persistence.
- LangGraph is appropriate for Donna because the runtime needs explicit state, nodes, conditional transitions, checkpoints, and resumable workflows.
- Durable checkpointers and stable `thread_id` values are required for production interrupt/resume.
- Interrupt payloads should be JSON-serializable, and side effects around interrupts must be idempotent.
- Observability is still a production maturity gap; LangSmith-style tracing or an equivalent trace-review process should be added before a full launch claim.

## TASK 009 Result

- Created `docs/DONNA_FINAL_LAUNCH_READINESS_REPORT.md`.
- Final verdict: `LIVE BETA READY`.
- Full `LAUNCH READY` was not claimed.

TASK 009 validation:

- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.
- `source .venv/bin/activate && python3 -m pytest tests/acceptance -q` - passed, 15 passed.
- `source .venv/bin/activate && USE_DONNA_GRAPH=true python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 8 passed.

Final server check:

- `jobhunter-ai-v3.service` active;
- MainPID `96857`;
- V3 poller count `1`;
- old V1/V2 process count `0`;
- running interpreter `/usr/bin/python3.11`;
- Python `3.11.15`;
- `USE_DONNA_GRAPH=true` by classification only;
- `.env` exists with `0600`;
- recent service log secret-pattern hits `0`.

Final verdict rationale:

DonnaGraph is live-enabled, server validation and live Telegram acceptance have passed after fixing live-only production bugs, and rollback is verified. The project remains short of `LAUNCH READY` because planner context bias, live reminder action-button completeness, 11 pre-existing unrelated test failures, dependency pinning, and observability remain open.

## Stop Condition

Sprint 17 is complete. Do not start another sprint without explicit user authorization.

## TASK 007 Runtime Unblock Attempt (2026-07-08)

### Official Docs Reviewed

- `https://docs.langchain.com/oss/python/langgraph/deploy`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/langsmith/observability`

None of these pages mandate a specific Python version for LangGraph; the project's Python 3.11 requirement is a project-adopted validation choice. Confirmed again: production needs a durable checkpointer, `thread_id` under 255 chars, and idempotent side effects before `interrupt()` (code before the interrupt point re-runs on resume).

### Result

- Installed stable Python 3.11.15 on the server via `ppa:deadsnakes/ppa` (default Jammy `python3.11` was only `3.11.0~rc1`).
- Rebuilt `.venv` on Python 3.11.15, reinstalled the project with `pip install -e ".[test]"`, ran `alembic upgrade head`.
- Non-DonnaGraph production validation (`secret_scan.py`, `run_all_debug_checks.py` with `USE_DONNA_GRAPH=false`) passed cleanly on Python 3.11.15.
- Restarted `jobhunter-ai-v3.service` on the new venv with `USE_DONNA_GRAPH` still unset. Service healthy: one poller, no old V1/V2, `.env` at `0600`, 0 secret-pattern log hits.
- Running the fuller DonnaGraph validation suite under real native interrupts (only active when Python >= 3.11, via `DonnaGraphTestHarness.native_interrupts_enabled`) surfaced a genuine, reproducible bug: `_context_retrieval_node` can receive an empty state during `Command(resume=...)` for DB-backed/persistent-checkpointer scenarios, raising `KeyError: 'user_id'` (5 test failures total across `tests/acceptance`, `tests/e2e/test_donna_graph_db_tools.py`, `tests/e2e/test_donna_graph_persistence.py`, and `tests/e2e/test_jobhunter_agent_donna_graph_adapter.py`). The narrow dedicated `tests/e2e/test_donna_graph_native_interrupts_py311.py` still passes because it does not exercise the DB-backed/persistent-checkpointer path.
- **DonnaGraph was not enabled.** `USE_DONNA_GRAPH` was never set to `true` on the live service.

### Full Sanitized Details

See `sprints/sprint_17_donna_graph_launch_readiness/TASK_007_CONTROLLED_LIVE_BETA_ENABLEMENT.md` → "Runtime Unblock Attempt — Python 3.11 Migration (2026-07-08)" for exact commands, failure traces, and root-cause analysis.

### Mandatory Rule For Next Agent

Before executing further Sprint 17 work:

1. Fix the DonnaGraph native-interrupt resume-state bug in `app/graphs/donna_graph.py` (state reconstruction on `Command(resume=...)` for DB-backed/persistent-checkpointer scenarios).
2. Rerun the full validation suite listed in the TASK 007 file, locally and on the server, on Python 3.11.
3. Only resume TASK 007 controlled enablement after all of those pass.
4. Do not weaken or skip tests to work around the failure.
5. Do not enable `USE_DONNA_GRAPH` until the fix is validated.

## TASK 007 Native-Interrupt Bug Fix (2026-07-08, continued)

### Result

Found and fixed **4 distinct bugs** in `app/graphs/donna_graph.py`, all only reachable through the native `interrupt()`/`Command(resume=...)` path (gated by `native_interrupts_enabled = sys.version_info >= (3, 11)`):

1. `handle_callback` resumed *any* pending workflow with an approval-shaped payload, even when the workflow was still paused at `missing_time_interrupt` (not yet `approval_interrupt`) — misrouting Cancel/Confirm during the missing-time phase. Fixed by guarding the native resume branch to require `pending.get("status") == "awaiting_confirmation"`, falling through to the existing (already-correct) `_callback_graph` path otherwise.
2. `_approval_node` had a literal hardcoded `"at 11:30"` in the confirmation prompt instead of formatting the real `normalized_datetime_local`. Fixed with a new `_format_time_for_display(...)` helper.
3. `_tool_execution_node` never resynced `state["pending_workflow"]` with the harness's authoritative `self._pending_by_workflow_id` cache after a tool mutated it (e.g., marking a workflow `"completed"`), so `_persistence_node` re-indexed the stale pre-tool-execution copy afterward, breaking duplicate-confirm idempotency and leaving `pending_workflow.status` wrong in results. Fixed by resyncing `state["pending_workflow"]` from the cache after tool execution when a `workflow_id` is present.
4. Every new `DonnaGraphTestHarness` instance defaulted to a fresh `InMemorySaver()` unless a checkpointer was explicitly injected — breaking checkpoint continuity across separate harness instances that share a durable `session_factory` (exactly the pattern `JobHunterAgent._handle_with_donna_graph` uses: a new harness per Telegram message). Fixed with a `session_factory`-keyed `weakref.WeakKeyDictionary` cache (`_SHARED_CHECKPOINTERS` / `_default_checkpointer_for`) so instances pointed at the same backing store share one checkpointer, mirroring real durable-checkpointer behavior.

Full sanitized root-cause analysis, exact diffs description, and every validation command/result: `sprints/sprint_17_donna_graph_launch_readiness/TASK_007_CONTROLLED_LIVE_BETA_ENABLEMENT.md` → "Native-Interrupt Resume Bug Fix (2026-07-08, continued)".

### Validation

- Full target suite passes locally on Python 3.11.15 (dependency-matched to server) **and** on the Python 3.9.6 compatibility path (no regression), and on the server (Python 3.11.15) after deploying only the fixed `app/graphs/donna_graph.py`.
- 11 pre-existing, unrelated test failures (`tests/presentation`, `tests/integration/test_tools_flow.py`, `tests/integration/test_telegram_transport.py`) confirmed to reproduce identically on the untouched Python 3.9 dev venv — out of scope, not touched.
- `secret_scan.py` and `run_all_debug_checks.py` (USE_DONNA_GRAPH=false) pass locally and on the server.
- Server restarted (cache cleared, only `jobhunter-ai-v3.service`) to load the fixed code; `USE_DONNA_GRAPH` remains unset. Post-restart: active, MainPID `90074`, one poller, `0` old V1/V2 processes, `.env` at `0600`, `0` secret-pattern log hits.

### DonnaGraph Enabled?

No. `USE_DONNA_GRAPH` was never set to `true` on the live service during this fix.

### Next Task (superseded — see below)

TASK 007's validation gates are all closed. The next task should perform TASK 007's controlled enablement itself, as a distinct explicitly-authorized action: set `USE_DONNA_GRAPH=true` in the protected server env, restart only `jobhunter-ai-v3.service`, verify one poller / no secret leakage / rollback readiness, then TASK 008 (live beta acceptance) can begin. Do not start TASK 008 before TASK 007 is complete.

## TASK 007 Controlled Enablement (2026-07-08, continued)

### Result

User explicitly authorized the live flag flip. Pre-checks (service active, one poller, no old V1/V2, `.env` at `600`, `USE_DONNA_GRAPH` not set, 0 secret-log hits, PostgreSQL active) all passed before any change. Appended `USE_DONNA_GRAPH=true` to `/home/ubuntu/JobHuntingAiSecretaryV3/.env` (key did not previously exist; file contents never printed), preserved `600` permissions, restarted only `jobhunter-ai-v3.service`.

Post-change verification: service active (MainPID `90757`, new PID confirming restart), exactly one V3 poller, `0` old V1/V2 processes, running process confirmed `USE_DONNA_GRAPH=true` by classification only (never printed), `.env` still `600`, `0` secret-pattern log hits, PostgreSQL untouched, clean polling startup in logs.

Rollback command verified and documented (not executed — enablement succeeded):
```bash
sed -i "s/^USE_DONNA_GRAPH=.*/USE_DONNA_GRAPH=false/" /home/ubuntu/JobHuntingAiSecretaryV3/.env
chmod 600 /home/ubuntu/JobHuntingAiSecretaryV3/.env
sudo systemctl restart jobhunter-ai-v3.service
```

Real Telegram acceptance testing was **not** run in this step (belongs to TASK 008). No launch-ready claim was made.

### DonnaGraph Enabled?

**Yes.** `USE_DONNA_GRAPH=true` is live on the server as of this handoff.

### Safety Rules (unchanged, now load-bearing since DonnaGraph is live)

- Do not stop or start additional pollers.
- Do not print `.env` or any secret.
- Keep rollback one env-flag edit + one restart away (documented above).
- Do not claim launch readiness until TASK 008 and TASK 009 complete.

### Next Task (superseded — see below)

**TASK 008 - Live Beta Acceptance And Rollback Gate**, as its own separately-authorized step. TASK 008 owns real Telegram acceptance testing (casual conversation, messy reminder, missing-time follow-up, confirm/duplicate-confirm, cancel, mark done, save note, read memory, list inventory, unsupported/risky request) and rollback-gate verification with DonnaGraph live. Do not start TASK 008 without explicit authorization.

## TASK 008 Live Beta Acceptance And Rollback Gate (2026-07-08, continued)

### Result

User explicitly authorized live acceptance testing. Live Telegram testing was performed via Telethon against two dedicated test Telegram accounts (never the operator's personal account, never using the bot token to impersonate a user). Telethon session files were kept outside the repo, chmod 600, never committed; login credentials were used transiently and never printed.

The first live run immediately surfaced a severe, systemic bug: every message failed with a generic safe-failure error. Investigation (via a sanitized diagnostic script with all secret-pattern output filtered before viewing) found **4 real production bugs**, all only reachable through the real live-Telegram + real-`AsyncPostgresSaver`-checkpointer configuration — none were caught by any prior local or server pytest suite because every test environment used `InMemorySaver` and never exercised the real Telegram callback_data round-trip:

1. **Sync/async checkpointer crash**: `_load_pending_for_thread` and `_state_after_interrupt_if_needed` called the synchronous `graph.get_state(config)`, which raises `asyncio.InvalidStateError` under `AsyncPostgresSaver`. Fixed with `await ...aget_state(...)`.
2. **Button delivery crash**: DonnaGraph's `_approval_node` built plain-dict buttons; `telegram_delivery.py` requires typed `ButtonSpec` objects. Any response with Confirm/Cancel buttons silently failed to deliver (user got zero response, exception raised outside DonnaGraph's own safe-catch). Fixed by reusing the existing `build_interrupt_keyboard()` helper.
3. **Duplicate DB rows**: `_clarification_node` never reused an existing `pending_id`, creating a new orphaned row every time. Fixed by carrying forward `pending_id`.
4. **Callback-data truncation (launch-blocking for all real users)**: `_thread_key` used `:` as a separator inside a value embedded in Telegram callback_data, which is parsed with a 4-part `.split(":")` — truncating every workflow_id and breaking every live Confirm/Cancel button press in production. Fixed by changing the separator to `_`; updated 2 tests (`test_donna_graph_checkpoint_interrupts.py`, `test_donna_graph_native_interrupts_py311.py`) that hardcoded the old literal.

Each fix was validated with the full local test suite (Python 3.11.15 and the Python 3.9.6 compatibility path), the full server test suite, `secret_scan.py`, and `run_all_debug_checks.py` (USE_DONNA_GRAPH=false), then deployed and re-verified live via real Telegram round-trips (not just local/server pytest) before moving to the next fix.

### Rollback Gate

Executed as an explicit verification: `USE_DONNA_GRAPH=false` → restart → verified active/one-poller/`.env` 600 → sent a live message and confirmed the default (non-DonnaGraph) path returns a safe, non-crashing response → `USE_DONNA_GRAPH=true` restored → restart → verified active/one-poller/`USE_DONNA_GRAPH=true`/`.env` 600/PostgreSQL untouched. **Rollback is verified working.**

### Findings Left Open (documented, not fixed)

- **Planner context bias**: when a chat has a pending "awaiting_confirmation" reminder, the real LLM planner sometimes misclassifies an unrelated subsequent message as continuing that reminder. Confirmed present in **both** the DonnaGraph path and the pre-existing default `JobHunterAgent` path (tested during the rollback-gate verification on the same chat) — this is a pre-existing characteristic, not a new DonnaGraph regression. Needs a dedicated follow-up task on `DonnaPlanner`/`_PendingWorkflowAdapter` prompt/context design.
- **Mark Done / Cancel Reminder / Edit Time buttons**: not currently attached to DonnaGraph's live confirm-flow reminder card. Not exercised in this session's live testing (scenario 6). Needs a product decision on whether/how to wire these into the live confirm flow.
- **Stale buttons on terminal messages**: Confirm/Cancel buttons remain visible (but functionally inert — safely hit the idempotent terminal-state guard) on "Reminder set"/"Done — I won't set that reminder" messages. Cosmetic.
- 11 pre-existing, unrelated test failures (`tests/presentation`, `tests/integration/test_tools_flow.py`, `tests/integration/test_telegram_transport.py`) remain — confirmed unrelated to DonnaGraph in a prior session, still need an explicit fix-vs-out-of-scope decision before TASK 009.

### Data Note

Test accounts (not the operator's personal account) accumulated several `pending_clarifications` rows during testing. Per the explicit "do not delete data" rule, no cleanup was performed — left for the user to decide.

### DonnaGraph Enabled?

**Yes**, and left enabled after this task. No launch-ready claim was made.

### Next Task

**TASK 009 - Final Launch Readiness Report**, as its own separately-authorized step. Should explicitly weigh the findings above (planner context bias, Mark Done gap, 11 pre-existing test failures) before issuing any `LAUNCH READY` / `LIVE BETA READY` / `LAUNCH BLOCKED` verdict.

## Final Launch Cleanup And Verification (2026-07-08)

### Result

Sprint 17 final verdict is now `LAUNCH READY` for the controlled V3 launch path.

After the original `LIVE BETA READY` report, the remaining launch blockers were closed:

- fixed planner stale-pending context capture for clear casual messages;
- attached Mark Done / Edit Time / Cancel Reminder buttons to DonnaGraph-created reminder results;
- resolved the previously documented presentation/integration test failures;
- made DonnaGraph checkpoint button state JSON-safe and converted back to `ButtonSpec` only at the Telegram presentation boundary;
- captured validated production dependency versions in `constraints/production.txt`;
- added `docs/OBSERVABILITY_RUNBOOK.md`.

### Final Validation

- Local full pytest: `236 passed, 7 skipped`.
- Local `scripts/run_all_debug_checks.py`: passed.
- Local `scripts/secret_scan.py`: passed.
- Server install through production constraints: passed.
- Server `scripts/run_all_debug_checks.py`: passed.
- Server full pytest under live `USE_DONNA_GRAPH=true`: `238 passed, 5 skipped`.
- Server service restarted after validation: active, MainPID `99328`, one V3 poller, old V1/V2 count `0`, `.env` `0600`, secret log hits `0`, recent errors `0`, recent ButtonSpec checkpoint warnings `0`.
- Live Telethon smoke: casual greeting, messy reminder, time follow-up, Confirm, Mark Done, save note, read memory, and risky refusal all passed with no leak-pattern hits.

### Final Server State

- DonnaGraph remains live-enabled with `USE_DONNA_GRAPH=true`.
- `jobhunter-ai-v3.service` is active.
- PostgreSQL data was left untouched.
- No V1/V2 runtime is running.
- No secrets were printed.
- Rollback remains one protected `.env` flag edit plus one service restart away.

### Next Step

Do not start Sprint 18 automatically. Recommended post-launch work: monitor sanitized service logs, decide what to do with beta test data, expand live acceptance coverage for more Persian/Finglish phrasings, and optionally enable LangSmith tracing later.
