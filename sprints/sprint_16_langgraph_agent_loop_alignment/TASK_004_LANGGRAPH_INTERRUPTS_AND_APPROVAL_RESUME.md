# TASK 004 - LangGraph Interrupts And Approval Resume

## Status

Deferred for native interrupt completion on current local runtime.

Updated on 2026-07-08.

Official docs reviewed before implementation:

- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langchain/human-in-the-loop`

Implementation notes:

- DonnaGraph now includes graph-owned missing-time and approval interrupt nodes.
- Native interrupt nodes are gated by `native_interrupts_enabled`, which is true only on Python 3.11+.
- The current local runtime is Python 3.9.6. In this environment, LangGraph `interrupt()` raises `RuntimeError: Called get_config outside of a runnable context` during async graph execution.
- Because of that framework/runtime limitation, the tested Python 3.9 path keeps the compatibility resume behavior while preserving checkpointed graph state.
- Tool execution still happens only after confirmation in the tested path.
- Duplicate confirm/cancel safety remains covered by acceptance and E2E tests.

To complete this task fully:

- Run DonnaGraph under Python 3.11+.
- Enable native `interrupt()` execution path.
- Add tests asserting `__interrupt__` payloads and `Command(resume=...)` continuation for missing time, approve, and reject.

2026-07-08 update:

- User explicitly approved continuing to TASK 005 despite this native-interrupt blocker.
- The blocker remains tracked and must be resolved before live DonnaGraph rollout.

## Goal

Model DonnaGraph clarification and approval flows using official LangGraph interrupt/resume semantics instead of manual callback state handling.

## Mandatory Pre-Implementation Web Research

Before editing code, the AI must perform real-time official docs review.

Required official references:

- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langchain/human-in-the-loop`

The AI must record:

- Current interrupt API.
- Current resume API.
- Current `Command(resume=...)` guidance.
- Current approval/reject examples.
- Requirements for idempotent side effects around interrupts.

## Official Docs Concepts To Apply

- Interrupt pauses graph execution.
- Resume continues the same graph thread.
- Approval payloads should be JSON-serializable.
- Sensitive writes should occur after approval, not before.
- Side effects before interrupt must be idempotent or avoided.

## Local Files To Inspect

- `app/graphs/donna_graph.py`
- `app/presentation/buttons.py`
- `app/transport/telegram_callbacks.py`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`
- `tests/e2e/test_donna_graph_persistence.py`
- `tests/transport/test_telegram_callbacks.py`

## Work Required

1. Convert missing-time clarification to a graph interrupt or equivalent LangGraph resume pattern.
2. Convert reminder confirmation to a graph interrupt.
3. Resume Confirm with approved decision.
4. Resume Cancel with rejected decision.
5. Ensure duplicate Confirm/Cancel remains safe.
6. Ensure tool execution happens only after approval.
7. Keep Telegram callback rendering out of this task unless needed for local tests.

## Acceptance Criteria

- Clarification payload is graph-owned and JSON-serializable.
- Approval payload is graph-owned and JSON-serializable.
- Resume uses official LangGraph semantics.
- Confirm creates exactly one reminder.
- Cancel creates no reminder.
- Duplicate callbacks remain safe.
- No internal state leaks.

## Validation

Run:

```bash
source .venv/bin/activate && python3 -m pytest tests/acceptance -q
source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_persistence.py -q
source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_db_tools.py -q
source .venv/bin/activate && python3 scripts/secret_scan.py
```

## Stop Condition

Stop after local interrupt/resume tests pass. Do not wire live Telegram.
