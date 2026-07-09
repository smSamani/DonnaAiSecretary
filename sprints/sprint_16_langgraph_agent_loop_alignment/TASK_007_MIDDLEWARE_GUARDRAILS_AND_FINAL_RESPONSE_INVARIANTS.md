# TASK 007 - Middleware, Guardrails, And Final Response Invariants

## Status

Completed.

Completed on 2026-07-08.

Official docs reviewed before implementation:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langchain/middleware`
- `https://docs.langchain.com/oss/python/langchain/guardrails`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`

Implementation notes:

- DonnaGraph now has a deterministic `input_guardrail` graph node before planner execution.
- Risky/destructive requests are blocked before planner/model/tool execution.
- DonnaGraph terminal paths now flow through `final_response_node` and `response_guardrail_node`.
- Tool execution errors are caught and converted to safe failure responses.
- Final responses use centralized sanitization, including secret redaction and internal-state leak blocking.
- Added `tests/ai/test_donna_graph_guardrails.py`.

## Goal

Centralize DonnaGraph safety, middleware-like guardrails, response sanitization, and final-response invariants.

## Mandatory Pre-Implementation Web Research

Before editing code, the AI must perform real-time official docs review.

Required official references:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langchain/middleware`
- `https://docs.langchain.com/oss/python/langchain/context-engineering`
- `https://docs.langchain.com/oss/python/langchain/human-in-the-loop`

The AI must record:

- Current middleware lifecycle guidance.
- Current guardrail/middleware examples.
- Current context management advice.
- Current human steering/approval advice.

## Official Docs Concepts To Apply

- Middleware shapes behavior around the agent loop.
- Guardrails should enforce deterministic policy, not rely only on prompts.
- Context management should prevent bloated or unsafe context.
- Humans should steer sensitive actions before execution.

## Local Files To Inspect

- `app/graphs/donna_graph.py`
- `app/utils/sanitization.py`
- `app/logging.py`
- `app/agent/result.py`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`
- `tests/test_logging_and_errors.py`
- `tests/runtime/test_failure_recovery.py`

## Work Required

1. Add or centralize final response sanitization for DonnaGraph.
2. Ensure no user-facing response contains:
   - `Needs clarification`
   - `missing_`
   - `failed_tool`
   - `internal_error`
   - `Traceback`
   - raw callback payloads
   - `agent:int:`
   - `agent:rem:`
3. Add bounded-loop/max-step guard if planner/tool/reflection loop exists.
4. Add deterministic risky/destructive request guard.
5. Add safe model/tool failure response path.
6. Add tests for leak guard and safe failures.

## Acceptance Criteria

- Final response node is the only user-facing text path.
- Internal state leak tests pass.
- Model/tool failure does not expose secrets or stack traces.
- Guardrails are deterministic and tested.

## Validation

Run:

```bash
source .venv/bin/activate && python3 -m pytest tests/acceptance -q
source .venv/bin/activate && python3 -m pytest tests/runtime tests/agent tests/utils -q
source .venv/bin/activate && python3 scripts/secret_scan.py
```

## Stop Condition

Stop after safety invariants are graph-owned and tested. Do not wire Telegram.
