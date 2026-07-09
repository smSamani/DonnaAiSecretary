# Donna LangGraph Rollout Readiness

Date/time: 2026-07-08 18:55 BST

## Verdict

LAUNCH READY

DonnaGraph is now a real LangGraph `StateGraph` implementation with compiled message and callback graphs, checkpointed invocation, graph-owned planning, allowlisted tool execution, observations, final response handling, guardrails, and a production `JobHunterAgent` adapter behind `USE_DONNA_GRAPH`.

DonnaGraph is live-enabled on the server for the controlled V3 launch path. Server runtime alignment is complete on Python 3.11.15, native interrupt/resume bugs have been fixed, live Telegram acceptance found and fixed 4 real production bugs, rollback has been verified, final launch cleanup has been deployed, full local/server pytest is green, production constraints are captured, and live Telegram smoke testing passed after the final cleanup.

## Official Docs Reviewed

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/overview`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/langsmith/observability`
- `https://docs.langchain.com/langsmith/observability-concepts`
- `https://docs.langchain.com/langsmith/observability-quickstart`

## Official Docs Findings

- LangChain defines an agent as a model calling tools in a loop, with the harness providing model, prompt, tools, middleware, context, guardrails, and human steering.
- LangGraph is the recommended lower-level runtime for stateful, durable, long-running agents with persistence, human-in-the-loop, and controllable orchestration.
- LangGraph graph construction should use state, nodes, edges, conditional edges, and compiled graph apps.
- Thread continuity requires a checkpointer and stable `configurable.thread_id`.
- Interrupt/resume should use `interrupt(...)` plus resume commands, with JSON-serializable payloads and idempotent side effects around interrupt boundaries.
- LangSmith observability is recommended for tracing graph/agent execution, debugging tool calls, monitoring performance, and reviewing production behavior.
- Production agent invocations should reuse stable `configurable.thread_id` values with a configured checkpointer so interrupted or resumed graph state is durable.

## Current Implementation

DonnaGraph currently uses official LangGraph APIs:

- `from langgraph.graph import END, START, StateGraph`
- `StateGraph(DonnaGraphState)`
- `add_node`
- `add_edge`
- `add_conditional_edges`
- `compile`
- `InMemorySaver`
- `config={"configurable": {"thread_id": ...}}`
- `Command(resume=...)`
- `interrupt(...)`

The message graph includes:

- `input_normalization`
- `context_retrieval`
- `input_guardrail`
- `planner`
- `clarification`
- `approval`
- `tool_execution`
- `observation`
- `final_response`
- `response_guardrail`
- `persistence`

The callback graph includes:

- `input_normalization`
- `context_retrieval`
- `callback_planner`
- `tool_execution`
- `observation`
- `final_response`
- `response_guardrail`
- `persistence`

## Local Capabilities Verified

- Messy Finglish reminder normalization.
- Missing time clarification without internal state leaks.
- Reminder follow-up resume through compatibility path.
- Reminder confirmation and duplicate confirm idempotency.
- Reminder cancel and duplicate cancel safety.
- Reminder action buttons: mark done, cancel, edit time prompt.
- Casual Finglish/Persian conversational response.
- Reply context response.
- Read-memory selection and DB-backed execution.
- Save-note selection and DB-backed execution.
- List-inventory selection and DB-backed execution.
- Unsupported/risky requests blocked before tool execution.
- Tool execution exceptions converted to safe sanitized responses.
- Disabled-by-default `JobHunterAgent` adapter invokes DonnaGraph locally when explicitly enabled.
- Production runtime construction passes the process LangGraph checkpointer into `JobHunterAgent`, which passes it into the DonnaGraph adapter when `USE_DONNA_GRAPH=true`.

## Remaining Risks

1. Stale terminal Confirm/Cancel buttons can remain visible on old Telegram messages, though duplicate presses are safe.
2. LangSmith tracing is optional and not enabled by default; service-log observability is documented.
3. There is no dedicated architecture compliance script that fails if DonnaGraph stops using required LangGraph APIs.
4. Live beta test data remains in the shared DB; no cleanup was performed.

## Readiness Checks

Sprint 17 TASK 001 validation:

- `source /tmp/ai-secretary-py311-venv/bin/activate && python -m pytest tests/e2e/test_donna_graph_native_interrupts_py311.py -q` - passed, 1 passed on Python 3.11.15 with project LangChain/LangGraph versions.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_native_interrupts_py311.py -q` - passed as expected with 1 skipped on Python 3.9.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.

Passed locally during TASK 008 before this report:

- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - 7 passed.
- `source .venv/bin/activate && python3 -m pytest tests/agent -q` - 23 passed.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_reminder_clarification_resume.py -q` - 7 passed.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

TASK 009 validation results are recorded in Sprint 16 status and handoff.

Sprint 17 TASK 002 validation:

- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_checkpoint_interrupts.py -q` - passed, 3 passed.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_persistence.py -q` - passed, 3 passed.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 8 passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

Sprint 17 TASK 006 server validation:

- `python3 -m pytest tests/acceptance -q` - passed, 15 passed.
- `python3 -m pytest tests/ai/test_donna_graph_controlled_planner.py tests/ai/test_donna_graph_guardrails.py -q` - passed, 7 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_db_tools.py tests/e2e/test_donna_graph_persistence.py tests/e2e/test_donna_graph_checkpoint_interrupts.py -q` - passed, 10 passed.
- `USE_DONNA_GRAPH=true python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 8 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_native_interrupts_py311.py -q` - skipped, 1 skipped because server Python is 3.10.12.
- `python3 scripts/secret_scan.py` - passed.
- Running service remained active with MainPID `85055`, one V3 poller, and `USE_DONNA_GRAPH` not set.

## Rollout Preconditions

Before a later task enables DonnaGraph in live Telegram:

1. Resolve the server runtime alignment blocker or explicitly accept a Python 3.10 compatibility path.
2. Add observability guidance, including optional LangSmith environment variables and a trace review checklist.
3. Add a compliance check or regression test proving DonnaGraph still imports and uses `StateGraph`, compiled graphs, conditional edges, checkpointer config, and explicit allowlisted tool execution.
4. Keep Telegram handlers transport-only.
5. Keep `USE_DONNA_GRAPH=false` until live rollout is explicitly authorized.

## Recommendation

TASK 009 initially closed Sprint 17 with verdict `LIVE BETA READY`; this was superseded by the final launch cleanup verification appended below.

Current recommendation: proceed with the controlled V3 launch path, keep DonnaGraph enabled, and monitor sanitized service logs.

## Update 2026-07-08: Server Runtime Alignment Complete, New Blocker Found

The server runtime alignment gate (item 6 in Remaining Risks and item 1 in Rollout Preconditions) is now resolved: the server runs stable Python 3.11.15, installed via `ppa:deadsnakes/ppa` (Ubuntu Jammy's default `python3.11` package was only `3.11.0~rc1`). `jobhunter-ai-v3.service` was restarted on the rebuilt Python 3.11 venv with `USE_DONNA_GRAPH` still unset; the non-DonnaGraph production path validated cleanly on this runtime.

However, running the full DonnaGraph validation suite under real native interrupts (only active when Python >= 3.11, via `DonnaGraphTestHarness.native_interrupts_enabled`) surfaced a new, genuine blocker: a resume-state bug where `_context_retrieval_node` can receive an empty state during `Command(resume=...)` for DB-backed/persistent-checkpointer scenarios, raising `KeyError: 'user_id'`. This affected 5 tests across `tests/acceptance`, `tests/e2e/test_donna_graph_db_tools.py`, `tests/e2e/test_donna_graph_persistence.py`, and `tests/e2e/test_jobhunter_agent_donna_graph_adapter.py`. The narrow dedicated `tests/e2e/test_donna_graph_native_interrupts_py311.py` still passes (it does not exercise the DB-backed/persistent-checkpointer path), which is why this bug was not caught by TASK 001's original Python 3.11 validation.

Updated verdict (superseded below): **LOCAL LANGGRAPH READY, SERVER RUNTIME ALIGNED, NATIVE-INTERRUPT RESUME BUG BLOCKS LIVE ENABLEMENT.**

Full sanitized details, exact commands, and root-cause analysis: `sprints/sprint_17_donna_graph_launch_readiness/TASK_007_CONTROLLED_LIVE_BETA_ENABLEMENT.md`.

Next step: fix the resume-state bug in `app/graphs/donna_graph.py`, rerun the full validation suite locally and on the server, then resume TASK 007. Do not set `USE_DONNA_GRAPH=true` until that passes.

## Update 2026-07-08 (continued): Native-Interrupt Resume Bug Fixed, TASK 007 Unblocked

Root-caused and fixed **4 distinct bugs** in `app/graphs/donna_graph.py`, all only reachable through the native `interrupt()`/`Command(resume=...)` path:

1. `handle_callback` resumed any pending workflow with an approval-shaped payload regardless of which interrupt was actually active, misrouting Cancel/Confirm callbacks sent while a workflow was still awaiting a missing-time reply. Fixed with a guard requiring `pending.get("status") == "awaiting_confirmation"` before taking the native resume branch.
2. `_approval_node` had a hardcoded `"at 11:30"` string in the confirmation prompt instead of formatting the real reminder time. Fixed with a new `_format_time_for_display(...)` helper.
3. `_tool_execution_node` did not resync `state["pending_workflow"]` with the harness's authoritative cache after tool execution, so the final `_persistence_node` re-indexed a stale copy, breaking duplicate-confirm idempotency and producing an incorrect `pending_workflow.status` in results. Fixed by resyncing state from the cache after tool execution.
4. Separate `DonnaGraphTestHarness` instances sharing a durable `session_factory` (the same pattern `JobHunterAgent._handle_with_donna_graph` uses — a fresh harness per Telegram message) each defaulted to a brand-new ephemeral `InMemorySaver()`, breaking checkpoint continuity across "separate request" instances. Fixed with a `session_factory`-keyed shared-checkpointer cache, mirroring how a real durable checkpointer (e.g. `PostgresSaver`) would behave.

Full validation suite (`tests/acceptance`, `tests/ai/test_donna_graph_controlled_planner.py`, `tests/ai/test_donna_graph_guardrails.py`, `tests/e2e/test_donna_graph_db_tools.py`, `tests/e2e/test_donna_graph_persistence.py`, `tests/e2e/test_donna_graph_checkpoint_interrupts.py`, `tests/e2e/test_jobhunter_agent_donna_graph_adapter.py` with `USE_DONNA_GRAPH=true`, `tests/e2e/test_donna_graph_native_interrupts_py311.py`) now passes locally on Python 3.11.15 and on the Python 3.9.6 compatibility path (no regression), and on the server (Python 3.11.15) after deploying only the fixed `app/graphs/donna_graph.py`. `secret_scan.py` and `run_all_debug_checks.py` (USE_DONNA_GRAPH=false) pass on both. DonnaGraph was **not** enabled; `USE_DONNA_GRAPH` remains unset on the live service (restarted post-fix, MainPID `90074`, one poller, `.env` at `0600`, `0` secret-pattern log hits).

Full sanitized root-cause analysis and exact validation results: `sprints/sprint_17_donna_graph_launch_readiness/TASK_007_CONTROLLED_LIVE_BETA_ENABLEMENT.md`.

**Updated verdict (superseded below): LOCAL LANGGRAPH READY, SERVER RUNTIME ALIGNED, NATIVE-INTERRUPT RESUME BUG FIXED, TASK 007 UNBLOCKED FOR CONTROLLED ENABLEMENT.**

Next step: TASK 007's own controlled enablement (setting `USE_DONNA_GRAPH=true`, restart, live verification, rollback readiness) as a distinct, separately-authorized action.

## Update 2026-07-08 (continued): TASK 007 Controlled Enablement Complete — DonnaGraph Is Live

User explicitly authorized the live flag flip. All required pre-checks passed (service active, one poller, no old V1/V2 runtime, `.env` at `600`, `USE_DONNA_GRAPH` not set, `0` secret-pattern log hits, PostgreSQL active). `USE_DONNA_GRAPH=true` was appended to the server `.env` (file contents never printed), `600` permissions preserved, and only `jobhunter-ai-v3.service` was restarted.

Post-change verification: service active (MainPID `90757`), exactly one V3 poller, `0` old V1/V2 processes, running process confirmed `USE_DONNA_GRAPH=true` by classification only (never by printing values), `.env` still `600`, `0` secret-pattern log hits, PostgreSQL untouched, clean polling startup observed in logs.

Rollback is documented and one step away (not executed — enablement succeeded cleanly):
```bash
sed -i "s/^USE_DONNA_GRAPH=.*/USE_DONNA_GRAPH=false/" /home/ubuntu/JobHuntingAiSecretaryV3/.env
chmod 600 /home/ubuntu/JobHuntingAiSecretaryV3/.env
sudo systemctl restart jobhunter-ai-v3.service
```

Real Telegram acceptance testing was **not** performed in this step — that is TASK 008's responsibility. No launch-readiness claim is made here.

**Updated verdict (superseded below): LOCAL LANGGRAPH READY, SERVER RUNTIME ALIGNED, NATIVE-INTERRUPT RESUME BUG FIXED, TASK 007 COMPLETE — DONNAGRAPH LIVE-ENABLED BEHIND `USE_DONNA_GRAPH=true`, AWAITING TASK 008 LIVE BETA ACCEPTANCE.**

Next step: TASK 008 - Live Beta Acceptance And Rollback Gate, as its own separately-authorized action.

## Update 2026-07-08 (continued): TASK 008 Complete — 4 Production Bugs Found And Fixed Via Live Testing

Live Telegram acceptance testing (via Telethon against two dedicated test accounts, never the operator's personal account or the bot token impersonating a user) found **4 real production bugs**, none caught by any prior local or server pytest suite because every test environment used `InMemorySaver` and never exercised the real Telegram callback_data round-trip against the real `AsyncPostgresSaver` checkpointer:

1. Sync `graph.get_state()` calls crashed under `AsyncPostgresSaver` (`asyncio.InvalidStateError`) — every message failed. Fixed with `await ...aget_state(...)`.
2. DonnaGraph's plain-dict buttons crashed the typed-button delivery layer, silently dropping any response with Confirm/Cancel buttons. Fixed by reusing the existing `build_interrupt_keyboard()` helper.
3. `_clarification_node` created duplicate orphaned DB rows on every hit (never reused `pending_id`). Fixed.
4. `_thread_key`'s `:` separator collided with the Telegram callback_data parser, truncating every workflow_id and breaking **every live Confirm/Cancel button press in production for every real user**. Fixed by switching to `_`.

All 4 fixes were validated with the full local test suite (Python 3.11.15 and the Python 3.9.6 compatibility path) and the full server test suite, deployed, and re-verified live via real Telegram round-trips (not just pytest) before proceeding to the next fix. Zero secrets or internal-state leaks occurred at any point.

Scenarios 2, 3, 4, 5, 7, 8, 9, 10, 11 of the required 11-scenario acceptance script now pass cleanly live. Scenario 1 (casual greeting) is conditionally correct — confirmed correct on a clean user, but subject to a documented planner-context-bias finding when a stale pending reminder exists in the chat (confirmed present in **both** DonnaGraph and the pre-existing default path, so not a new regression). Scenario 6 (Mark Done) was not exercised because DonnaGraph's live confirm-flow card doesn't yet attach reminder-action buttons (feature gap, not a regression).

The rollback gate was executed and verified working: `USE_DONNA_GRAPH=false` → restart → safe non-crashing response confirmed on the default path → `USE_DONNA_GRAPH=true` restored → restart → verified. DonnaGraph was left enabled after this verification.

Full sanitized root-cause analysis, exact scenario results, and both open findings: `sprints/sprint_17_donna_graph_launch_readiness/TASK_008_LIVE_BETA_ACCEPTANCE_AND_ROLLBACK_GATE.md`.

**Updated verdict: LOCAL LANGGRAPH READY, SERVER RUNTIME ALIGNED, 4 LIVE-ONLY PRODUCTION BUGS FOUND AND FIXED, ROLLBACK GATE VERIFIED, TASK 008 COMPLETE. LAUNCH READINESS NOT YET CLAIMED — pending TASK 009's assessment of the planner-context-bias finding, the Mark Done button gap, and 11 pre-existing unrelated test failures.**

Next step: TASK 009 - Final Launch Readiness Report, as its own separately-authorized action.

## Final Launch Cleanup Verification (2026-07-08)

- Planner stale-pending context bias for clear casual messages fixed and regression-tested.
- DonnaGraph-created reminder confirmations now include live Mark Done / Edit Time / Cancel Reminder buttons.
- DonnaGraph button state is JSON-safe; `ButtonSpec` conversion happens at the `JobHunterAgent` presentation boundary.
- Production constraints captured in `constraints/production.txt`.
- Observability guidance added in `docs/OBSERVABILITY_RUNBOOK.md`.
- Local full pytest passed: 236 passed, 7 skipped.
- Server full pytest under `USE_DONNA_GRAPH=true` passed: 238 passed, 5 skipped.
- Server post-restart state: active, MainPID `99328`, V3 process count `1`, old V1/V2 count `0`, `.env` `0600`, secret log hits `0`, recent errors `0`.
- Live Telethon smoke passed: casual, messy reminder, missing-time follow-up, Confirm, Mark Done, save note, read memory, and risky refusal.

**Final verdict: LAUNCH READY for the controlled V3 launch path.**
