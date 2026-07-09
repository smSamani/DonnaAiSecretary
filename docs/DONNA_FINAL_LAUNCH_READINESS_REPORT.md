# Donna Final Launch Readiness Report

Date/time: 2026-07-08 18:45 BST

## Final Verdict

LAUNCH READY

DonnaGraph is live-enabled on the Ubuntu server, controlled rollback has been verified, local and server full-suite validation are green, production dependency constraints are captured, observability guidance is documented, final launch-blocking cleanup items have been deployed, and a live Telethon smoke test passed end to end.

## Official Docs Reviewed

Reviewed on 2026-07-08 before writing this report:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/overview`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/langsmith/observability`

Current findings applied to this verdict:

- LangChain defines an agent as model plus harness, where the harness owns context, tools, middleware, guardrails, steering, and persistence concerns.
- LangGraph is appropriate for this runtime because Donna requires explicit state, graph nodes, conditional transitions, durable checkpoints, and resumable human-in-the-loop workflows.
- Production graph continuity requires a stable `configurable.thread_id` and a durable checkpointer. Memory-only checkpointing is not launch-safe for interrupted workflows.
- Interrupt/resume paths must use JSON-serializable payloads and idempotent side effects around interrupt boundaries.
- Observability through LangSmith-style tracing is recommended for production agent behavior. This project now has a documented service-log and optional LangSmith trace-review runbook.

## Completed

- Sprint 17 launch-readiness plan created and executed through TASK 009 plus final launch cleanup.
- TASK 001 validated native DonnaGraph interrupt/resume behavior on Python 3.11.15.
- TASK 002 wired production checkpointer injection into `JobHunterAgent` and DonnaGraph.
- TASK 003 inspected the server and identified the original Python runtime mismatch.
- TASK 004 documented and validated DonnaGraph production wiring behind `USE_DONNA_GRAPH`.
- TASK 005 deployed the latest code to the server with DonnaGraph disabled and passed server validation.
- TASK 006 ran deterministic DonnaGraph server validation without changing the live flag.
- TASK 007 installed stable Python 3.11.15 on the server, fixed native-interrupt bugs, and enabled DonnaGraph in a controlled, reversible way.
- TASK 008 ran live Telegram beta acceptance, found and fixed 4 live-only production bugs, verified rollback, and left DonnaGraph enabled.
- Final launch cleanup fixed planner stale-pending context bias for casual messages.
- Final launch cleanup attached reminder action buttons to DonnaGraph-created reminder confirmations.
- Final launch cleanup resolved the 11 previously documented presentation/integration test failures.
- Final launch cleanup made full local pytest pass: `236 passed, 7 skipped`.
- Final launch cleanup made full server pytest pass under the live-enabled environment: `238 passed, 5 skipped`.
- Final launch cleanup stores DonnaGraph buttons as JSON-safe state and converts them to `ButtonSpec` only at the Telegram presentation boundary.
- Production dependency constraints were captured in `constraints/production.txt` from the validated Ubuntu runtime.
- Operational observability guidance was added in `docs/OBSERVABILITY_RUNBOOK.md`.

## Live Validation Results

Current live server state:

- Host: `<SERVER_IP>`
- Service: `jobhunter-ai-v3.service`
- Service status: active
- MainPID at final check: `99328`
- V3 poller count: `1`
- Old V1/V2 process count: `0`
- Running interpreter: `/usr/bin/python3.11`
- Python version: `3.11.15`
- Running `USE_DONNA_GRAPH`: `true` by classification check only
- `.env` exists with permissions `0600`
- Recent service log secret-pattern hits: `0`
- PostgreSQL left untouched

Live Telegram TASK 008 scenarios:

- Messy Finglish reminder: passed.
- Missing-time follow-up: passed.
- Confirm reminder: passed.
- Duplicate confirm: passed, idempotent.
- Cancel pending reminder: passed.
- Save note: passed.
- Read memory: passed.
- List inventory: passed functionally, with old smoke-test data visible in the shared DB.
- Unsupported/risky request: passed, safely refused.
- Casual greeting: passed, and a regression now prevents stale pending reminder state from capturing clear casual check-ins.
- Mark Done / Cancel Reminder / Edit Time buttons: attached to DonnaGraph-created reminder results and verified live. Mark Done completed successfully from the live reminder card.

No tested user-facing response leaked `Needs clarification`, `missing_`, `failed_tool`, `internal_error`, raw tracebacks, raw callback payloads, or secrets.

## Bugs Found And Fixed

TASK 008 found and fixed 4 real production bugs that prior local/server tests did not catch because they required real Telegram and the real `AsyncPostgresSaver` checkpointer:

1. Synchronous `get_state()` calls crashed under `AsyncPostgresSaver`. Fixed with async `aget_state(...)`.
2. DonnaGraph returned plain dict buttons while Telegram delivery expected typed `ButtonSpec` objects. Fixed by using the existing `build_interrupt_keyboard(...)` helper.
3. `_clarification_node` failed to reuse `pending_id`, creating duplicate pending rows. Fixed by carrying forward the existing `pending_id`.
4. `_thread_key` used `:` inside callback payloads, colliding with Telegram callback parsing and breaking live Confirm/Cancel. Fixed by switching the separator to `_`.

Earlier TASK 007 native-interrupt validation also found and fixed 4 Python 3.11 native-resume bugs:

- misrouted callbacks during missing-time workflows;
- hardcoded `"at 11:30"` approval text;
- stale `pending_workflow` state after tool execution;
- per-instance in-memory checkpointers breaking continuity across separate harness instances.

## Validation Commands And Results

Local final TASK 009 validation:

- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.
- `source .venv/bin/activate && python3 -m pytest tests/acceptance -q` - passed, 15 passed.
- `source .venv/bin/activate && USE_DONNA_GRAPH=true python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 8 passed.
- `source .venv/bin/activate && python3 -m pytest tests/presentation tests/integration/test_tools_flow.py tests/integration/test_telegram_transport.py tests/ai/test_donna_planner.py tests/e2e/test_donna_graph_native_interrupts_py311.py -q` - passed, 40 passed, 2 skipped locally because Python 3.9 skips Python 3.11 native-interrupt tests.
- `source .venv/bin/activate && python3 -m pytest tests/acceptance tests/e2e/test_jobhunter_agent_donna_graph_adapter.py tests/ai/test_donna_planner.py -q` - passed, 29 passed.
- `source .venv/bin/activate && USE_DONNA_GRAPH=true python3 -m pytest tests/e2e/test_donna_graph_db_tools.py tests/e2e/test_donna_graph_persistence.py -q` - passed, 7 passed.
- `source .venv/bin/activate && python3 -m pytest -q` - passed, 236 passed, 7 skipped.

Previously recorded server validation after fixes:

- Server `secret_scan.py` - passed.
- Server `run_all_debug_checks.py` with `USE_DONNA_GRAPH=false` - passed.
- Server DonnaGraph acceptance tests - passed.
- Server planner/guardrail tests - passed.
- Server DB tools, persistence, and checkpoint tests - passed.
- Server adapter tests with test-only `USE_DONNA_GRAPH=true` - passed.
- Server native interrupt test on Python 3.11.15 - passed, not skipped.
- Live Telegram round-trips - passed except for the documented conditional/feature-gap cases.

Final server validation after launch cleanup deployment:

- Server install through `constraints/production.txt` - passed.
- Server `python3 scripts/secret_scan.py` - passed.
- Server `python3 scripts/run_all_debug_checks.py` - passed.
- Server focused presentation/integration/native-interrupt suite - passed, 42 passed.
- Server focused DonnaGraph launch suite with `USE_DONNA_GRAPH=true` - passed, 30 passed.
- Server full pytest under live-enabled environment - passed, 238 passed, 5 skipped.
- Service restarted after validation; final state active, MainPID `99328`, one V3 poller, old V1/V2 count `0`, `.env` permissions `0600`, secret-pattern log hits `0`, recent errors `0`.
- Recent ButtonSpec checkpoint warning count after JSON-safe state fix: `0`.

Final live Telethon smoke test:

- Casual Finglish greeting - passed, conversational response, no stale pending capture.
- Messy Finglish reminder - passed, asked for missing time naturally.
- Time follow-up - passed, resumed the same reminder and asked for confirmation.
- Confirm reminder - passed, created normalized reminder and showed Mark Done/Edit Time/Cancel Reminder buttons.
- Mark Done button - passed, reminder completed.
- Save note - passed.
- Read memory - passed.
- Risky request - passed, safe refusal.
- Leak-pattern check across captured responses - passed.

## Rollback Status

Rollback was executed and verified during TASK 008:

1. Set `USE_DONNA_GRAPH=false`.
2. Restarted only `jobhunter-ai-v3.service`.
3. Verified the service was active with one poller.
4. Sent a live Telegram message and confirmed a safe non-crashing default-path response.
5. Restored `USE_DONNA_GRAPH=true`.
6. Restarted only `jobhunter-ai-v3.service`.
7. Verified DonnaGraph was enabled again, service active, one poller, `.env` `0600`, PostgreSQL untouched, and no secret-pattern log hits.

Rollback remains one environment flag and one service restart away.

## Remaining Risks

- Stale Confirm/Cancel buttons can remain visible on already-sent historical terminal messages. Duplicate presses are safe and idempotent, but old Telegram messages cannot be retroactively edited unless explicitly tracked.
- Test data and pending workflow rows accumulated during live beta validation. They were not deleted because production data deletion was explicitly out of scope.
- LangSmith tracing is optional and not enabled by default. The documented launch path uses sanitized service logs plus optional future trace review.

## Known Limitations

- DonnaGraph is launch-ready for the controlled V3 release path.
- Current live acceptance covered the most important user workflows, but not every possible natural-language variation.
- The live list-inventory result included historical smoke-test data in the shared DB, which is data hygiene rather than a runtime failure.
- Production observability remains service-log centered unless optional LangSmith tracing is enabled later.

## Technical Debt

- Keep `constraints/production.txt` updated whenever production dependencies are intentionally changed.
- Add more regression tests that exercise DonnaGraph with `AsyncPostgresSaver` or an equivalent async checkpointer path, not only `InMemorySaver`.
- Add a test that drives Telegram callback parsing end-to-end so callback payload separator regressions cannot recur.
- Add a UI/card regression for typed `ButtonSpec` delivery.
- Add broader planner tests for stale pending workflow context versus unrelated new messages.
- Add LangGraph architecture compliance tests that fail if DonnaGraph stops using real `StateGraph`, conditional edges, explicit nodes, checkpointer config, and allowlisted tool execution.

## Security Notes

- No secrets were intentionally printed in validation output or docs.
- `.env` remained protected at `0600`.
- Secret scan passed locally and on the server.
- Recent live service logs had `0` secret-pattern hits at final check.
- Telegram testing used dedicated test accounts and never used the bot token to impersonate a user.

## Pre-Launch Must-Fix Items

These items remain operational follow-ups, not launch blockers:

1. Decide whether test data/pending rows should be cleaned up, archived, or left in place.
2. Add optional LangSmith tracing if deeper production trace review is desired.
3. Continue expanding natural-language live acceptance over time.

## Recommended Next Sprint Or Cleanup

Recommended next work after launch:

1. Keep DonnaGraph enabled and monitor sanitized service logs.
2. Plan post-launch polish around data hygiene, additional language coverage, and optional LangSmith tracing.
3. Keep `constraints/production.txt` current before future deploys.

## Final Verdict

LAUNCH READY

The system is ready for the controlled V3 launch path. DonnaGraph is live-enabled, validated locally and on the server, live-smoke-tested through Telegram, rollback is documented and previously verified, and no launch-blocking issues remain.
