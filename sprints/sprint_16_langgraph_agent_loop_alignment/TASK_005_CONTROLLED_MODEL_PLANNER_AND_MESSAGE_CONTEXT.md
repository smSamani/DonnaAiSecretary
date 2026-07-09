# TASK 005 - Controlled Model Planner And Message Context Node

## Status

Completed.

Completed on 2026-07-08.

Official docs reviewed before implementation:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langchain/structured-output`
- `https://docs.langchain.com/oss/python/langchain/context-engineering`
- `https://docs.langchain.com/oss/python/langchain/short-term-memory`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`

Implementation notes:

- DonnaGraph now owns a planner node that calls the controlled `DonnaPlanner`.
- Planner output is normalized through the Pydantic `DonnaPlan` schema.
- Unknown action/tool requests are mapped to `unsupported`.
- Non-allowlisted tool/workflow names are rejected.
- Low-confidence model plans route to safe clarification without tool execution.
- DonnaGraph state now carries compact `messages`, `planner_context`, and `planner_confidence`.
- Existing deterministic fallback is preserved for known acceptance scenarios and uncovered workflows.
- Added `tests/ai/test_donna_graph_controlled_planner.py`.

## Goal

Replace deterministic-only DonnaGraph planning with a controlled graph-owned planner node that can use structured model output while preserving deterministic safety fallbacks.

## Mandatory Pre-Implementation Web Research

Before editing code, the AI must perform real-time official docs review.

Required official references:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langchain/structured-output`
- `https://docs.langchain.com/oss/python/langchain/context-engineering`
- `https://docs.langchain.com/oss/python/langchain/short-term-memory`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`

The AI must record:

- Current guidance on messages in agent state.
- Current structured output strategy.
- Current context engineering guidance.
- Current short-term memory/thread guidance.

## Official Docs Concepts To Apply

- Agent state includes messages.
- Model gets the right context at the right time.
- Structured output should validate planner decisions.
- Context should be compact, relevant, and safe.
- Tool calls must remain allowlisted and graph-controlled.

## Local Files To Inspect

- `app/graphs/donna_graph.py`
- `app/ai/donna_planner.py`
- `app/ai/router.py`
- `app/ai/conversation_context.py`
- `docs/SECRETARY_PERSONA_AND_CONVERSATION.md`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`
- `tests/ai/test_donna_planner.py`

## Work Required

1. Define graph-owned planner schema.
2. Add message/context fields to DonnaGraph state if needed.
3. Build a planner node that can call structured LLM planning.
4. Preserve deterministic fallback for known acceptance scenarios.
5. Validate action/tool names against allowlist.
6. Map unknown model actions to `unsupported`.
7. Route low-confidence/ambiguous plans to clarification.
8. Do not execute tools from planner node.

## Acceptance Criteria

- Planner node outputs structured, validated plan.
- Planner node never executes tools.
- Unknown tool/action requests are unsupported.
- Casual Persian/Finglish does not route to unsupported.
- Messy reminder task normalization remains correct.
- Existing acceptance tests pass.

## Validation

Run:

```bash
source .venv/bin/activate && python3 -m pytest tests/acceptance -q
source .venv/bin/activate && python3 -m pytest tests/ai -q
source .venv/bin/activate && python3 -m pytest tests/agent -q
source .venv/bin/activate && python3 scripts/secret_scan.py
```

## Stop Condition

Stop after controlled planner tests pass. Do not add dynamic tool invention.
