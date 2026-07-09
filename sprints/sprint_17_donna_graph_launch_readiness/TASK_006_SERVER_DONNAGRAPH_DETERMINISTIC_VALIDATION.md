# TASK 006 - Server DonnaGraph Deterministic Validation

## Status

Completed.

## Goal

Run deterministic DonnaGraph validation on the server without enabling live Telegram DonnaGraph polling.

This task proves the server environment can execute DonnaGraph correctly before the live beta flag flip.

## Mandatory Pre-Implementation Web Research

Before making implementation decisions or writing code, the AI must perform real-time web review of the latest official LangChain/LangGraph documentation.

Required official references:

- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/langsmith/observability`

The AI must record reviewed URLs and current findings before touching the server.

Reviewed on 2026-07-08 14:48 BST:

- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/langsmith/observability`

Key findings:

- Interrupts require a checkpointer and stable `configurable.thread_id`; resume must reuse the same thread id and pass `Command(resume=...)`.
- Interrupt payloads must be JSON-serializable, and side effects before interrupts must be idempotent because nodes resume from the start of the interrupted node.
- Persistence docs distinguish thread-scoped checkpointers from cross-thread stores. Production continuity requires durable checkpointing; memory-only checkpointing is not restart-safe.
- Graph API validation should prove DonnaGraph remains a compiled `StateGraph` with explicit nodes, edges, conditional edges, and checkpointer-backed invocation.
- LangSmith observability is the official trace/debug path for production graph behavior, but this task only validates local server execution and log hygiene without enabling tracing secrets.

## Safety Rules

- Do not enable `USE_DONNA_GRAPH` in the running service.
- Do not start a second Telegram poller.
- Do not print secrets.
- Do not print `.env`.
- Do not delete data.
- Do not run real Telegram tests in this task.

## Work Required

1. Run DonnaGraph local tests on the server. Completed.
2. Run adapter tests on the server with flag enabled only inside test process. Completed with `USE_DONNA_GRAPH=true` on the pytest process only.
3. Validate native interrupt test if server Python is 3.11+. Completed as skip; server Python is 3.10.12.
4. Validate checkpointer behavior according to TASK 002 decision. Completed via checkpoint and persistence tests.
5. Confirm logs do not expose secrets. Completed; recent log secret-pattern hits were `0`.
6. Document server result. Completed.

## Acceptance Criteria

- Server DonnaGraph tests pass. Passed.
- Test-only `USE_DONNA_GRAPH=true` does not affect service env. Passed; running process still has `USE_DONNA_GRAPH` not set.
- Running service remains unchanged. Passed; MainPID stayed `85055`.
- No second poller is started. Passed; V3 poller count stayed `1`.

## Validation

Examples:

```bash
python3 -m pytest tests/acceptance -q
python3 -m pytest tests/e2e/test_donna_graph_db_tools.py -q
python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q
python3 -m pytest tests/e2e/test_donna_graph_native_interrupts_py311.py -q
python3 scripts/secret_scan.py
```

Results on 2026-07-08:

- `python3 -m pytest tests/acceptance -q` - passed, 15 passed.
- `python3 -m pytest tests/ai/test_donna_graph_controlled_planner.py tests/ai/test_donna_graph_guardrails.py -q` - passed, 7 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_db_tools.py tests/e2e/test_donna_graph_persistence.py tests/e2e/test_donna_graph_checkpoint_interrupts.py -q` - passed, 10 passed.
- `USE_DONNA_GRAPH=true python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 8 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_native_interrupts_py311.py -q` - skipped, 1 skipped because server Python is 3.10.12.
- `python3 scripts/secret_scan.py` - passed.

Post-validation service checks:

- `jobhunter-ai-v3.service` active.
- MainPID remained `85055`.
- V3 poller count: `1`.
- Old V1/V2 process count: `0`.
- `.env` permissions: `0600`.
- Running process `USE_DONNA_GRAPH`: not set.
- Recent log secret-pattern hits: `0`.

## Result

Deterministic DonnaGraph validation passed on the server without enabling DonnaGraph in the live Telegram service. Native Python 3.11 interrupt validation could not run on the server because the service runtime is Python 3.10.12; the test skipped as designed.

## Files Updated

- `docs/DONNA_LANGGRAPH_ROLLOUT_READINESS.md`
- `sprints/sprint_17_donna_graph_launch_readiness/TASK_006_SERVER_DONNAGRAPH_DETERMINISTIC_VALIDATION.md`
- `sprints/sprint_17_donna_graph_launch_readiness/STATUS.md`
- `sprints/sprint_17_donna_graph_launch_readiness/HANDOFF.md`
- `sprints/CURRENT_TASK.md`

## Stop Condition

Completed after deterministic server DonnaGraph validation. Live DonnaGraph was not enabled.
