# TASK 004 - DonnaGraph Production Wiring Behind Feature Flag

## Status

Completed.

## Goal

Prepare production runtime wiring so DonnaGraph can be enabled by `USE_DONNA_GRAPH=true` without changing the default live behavior.

The runtime must stay safe with `USE_DONNA_GRAPH=false`.

## Mandatory Pre-Implementation Web Research

Before making implementation decisions or writing code, the AI must perform real-time web review of the latest official LangChain/LangGraph documentation.

Required official references:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`

The AI must record reviewed URLs and current findings before editing code.

Reviewed on 2026-07-08 14:41 BST:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`

Key findings:

- LangChain defines an agent as model plus harness; the harness owns model context, tools, middleware, guardrails, and human steering.
- LangGraph graphs must be explicit state machines with nodes, edges, conditional edges, and compiled apps.
- Persistent conversation or workflow continuity requires a configured checkpointer and stable `configurable.thread_id`.
- Interrupt/resume workflows require durable checkpointing, JSON-serializable interrupt payloads, and idempotent side effects around interrupt boundaries.

## Local Files To Inspect

- `app/main.py`
- `app/config.py`
- `app/agent/jobhunter_agent.py`
- `app/graphs/donna_graph.py`
- `app/graphs/checkpointing.py`
- `tests/e2e/test_jobhunter_agent_donna_graph_adapter.py`
- `tests/transport`
- `docs/PRODUCTION_RUNBOOK.md`

## Work Required

1. Verify `USE_DONNA_GRAPH=false` remains default. Completed.
2. Ensure production `JobHunterAgent` can receive any required DonnaGraph checkpointer/runtime dependencies. Completed in TASK 002 and revalidated here.
3. Ensure Telegram handlers remain transport-only. Verified by transport tests; no handler code changed.
4. Ensure no direct DB writes are added to Telegram handlers. Verified; no handler code changed.
5. Ensure no dynamic tool calls or ReAct loops are introduced. Verified; no code change added either pattern.
6. Add/adjust tests proving flag-off path remains unchanged and flag-on path can invoke DonnaGraph locally. Existing adapter coverage passed.
7. Update runtime docs for the feature flag. Completed.

## Acceptance Criteria

- Default behavior unchanged. Passed.
- Flag-on behavior is explicitly testable. Passed.
- Production wiring compiles. Passed.
- Telegram handlers untouched except for pure adapter plumbing if unavoidable. Passed; no handler edits.
- No deployment. Passed.

## Validation

```bash
source .venv/bin/activate && python3 -m pytest tests/agent tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q
source .venv/bin/activate && python3 -m pytest tests/transport -q
source .venv/bin/activate && python3 scripts/secret_scan.py
source .venv/bin/activate && python3 scripts/run_all_debug_checks.py
```

Results on 2026-07-08:

- `source .venv/bin/activate && python3 -m pytest tests/agent tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 31 passed.
- `source .venv/bin/activate && python3 -m pytest tests/transport -q` - passed, 23 passed.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

## Files Updated

- `docs/RUNTIME_CONFIGURATION.md`
- `docs/PRODUCTION_RUNBOOK.md`
- `docs/DONNA_LANGGRAPH_ROLLOUT_READINESS.md`
- `sprints/sprint_17_donna_graph_launch_readiness/TASK_004_DONNAGRAPH_PRODUCTION_WIRING_FLAG.md`
- `sprints/sprint_17_donna_graph_launch_readiness/STATUS.md`
- `sprints/sprint_17_donna_graph_launch_readiness/HANDOFF.md`
- `sprints/CURRENT_TASK.md`

## Result

TASK 004 is complete. DonnaGraph remains disabled by default, the production `JobHunterAgent` adapter has checkpointer injection available, transport handlers remain unchanged, runtime docs now include `USE_DONNA_GRAPH`, and no deployment was performed.

## Stop Condition

Completed after local wiring tests passed. Do not deploy as part of TASK 004.
