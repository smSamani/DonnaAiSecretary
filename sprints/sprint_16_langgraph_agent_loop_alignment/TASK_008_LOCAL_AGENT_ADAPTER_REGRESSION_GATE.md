# TASK 008 - Local JobHunterAgent Adapter Regression Gate

## Status

Completed on 2026-07-08.

## Official Docs Review

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`

Findings recorded for TASK 008:

- LangChain agents are invoked with state updates, commonly including `messages`, and stable `thread_id` config is required for persisted conversation continuity.
- LangGraph graphs must be built from state, nodes, edges, and conditional edges, then compiled before invocation.
- Local graph persistence requires compiling with a checkpointer and invoking with `config={"configurable": {"thread_id": "..."}}`.
- Interrupt/resume should use official `interrupt(...)` and `Command(resume=...)` patterns, with JSON-serializable payloads and idempotent side effects around interrupt boundaries. DonnaGraph still gates native interrupts behind Python 3.11+ validation.

## Goal

Verify the real compiled DonnaGraph can be used by `JobHunterAgent` locally behind `USE_DONNA_GRAPH` while preserving the existing default runtime path.

## Mandatory Pre-Implementation Web Research

Before editing code, the AI must perform real-time official docs review.

Required official references:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`

The AI must record:

- Current invocation pattern for graph/agent state.
- Current `thread_id` and checkpointer requirements.
- Current interrupt/resume invocation pattern.

## Local Files To Inspect

- `app/agent/jobhunter_agent.py`
- `app/graphs/donna_graph.py`
- `app/main.py`
- `tests/e2e/test_jobhunter_agent_donna_graph_adapter.py`
- `tests/agent/test_agent_dispatch_hardening.py`
- `tests/e2e/test_reminder_clarification_resume.py`

## Work Required

1. Update local adapter to invoke compiled DonnaGraph.
2. Keep `USE_DONNA_GRAPH=false` by default.
3. Ensure disabled flag path remains unchanged.
4. Ensure enabled flag path supports:
   - conversational response
   - create reminder
   - reminder action
   - save note
   - read memory
   - unsupported
5. Ensure adapter maps graph outputs to `AgentResult`.
6. Ensure no Telegram handler changes are required.

## Work Completed

- Confirmed `JobHunterAgent` has a local DonnaGraph adapter behind `USE_DONNA_GRAPH`.
- Kept `USE_DONNA_GRAPH=false` by default.
- Expanded adapter regression tests for the enabled path:
  - conversational response;
  - create reminder;
  - reminder action;
  - save note;
  - read memory;
  - list inventory;
  - unsupported/no-tool behavior.
- Confirmed disabled flag path remains unchanged through `tests/agent`.
- No Telegram handler or live deployment changes were made.

## Acceptance Criteria

- Feature flag disabled: existing agent tests pass.
- Feature flag enabled: local DonnaGraph adapter tests pass.
- No live Telegram wiring.
- No default behavior change.

## Validation

Run:

```bash
source .venv/bin/activate && python3 -m pytest tests/agent -q
source .venv/bin/activate && python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q
source .venv/bin/activate && python3 -m pytest tests/e2e/test_reminder_clarification_resume.py -q
source .venv/bin/activate && python3 scripts/secret_scan.py
```

Then run:

```bash
source .venv/bin/activate && python3 scripts/run_all_debug_checks.py
```

## Stop Condition

Stop after local adapter regression passes. Do not enable DonnaGraph by default.

## Validation Result

- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 7 passed.
- `source .venv/bin/activate && python3 -m pytest tests/agent -q` - passed, 23 passed.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_reminder_clarification_resume.py -q` - passed, 7 passed.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed, no secrets detected.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed, all debug checks passed.
