# Sprint 16 - LangGraph Agent Loop Alignment

## Goal

Convert Donna from a custom harness/workflow prototype into a real controlled LangGraph agent loop that matches the official LangChain/LangGraph agent architecture while preserving all passing behavior and production safety guarantees.

## Why This Sprint Exists

The current project has strong infrastructure: tools, DB persistence, request-scoped sessions, idempotency, Telegram guards, acceptance tests, and a local DonnaGraph harness. However, the current `app/graphs/donna_graph.py` is not a real LangGraph `StateGraph`; it is a custom Python harness with graph-shaped helper functions.

Official LangChain docs define an agent as a model calling tools in a loop, with a harness around the loop that supplies prompt, tools, state, and middleware. Official LangGraph docs define LangGraph as the low-level orchestration runtime for long-running, stateful agents with persistence, human-in-the-loop, memory, and graph execution.

Sprint 16 closes that architecture gap.

## Mandatory Documentation Gate

Before executing any Sprint 16 task, the AI must perform a real-time web search or direct web review of the relevant official LangChain/LangGraph documentation.

Required baseline references:

- LangChain overview: `https://docs.langchain.com/oss/python/langchain/overview`
- LangChain agents: `https://docs.langchain.com/oss/python/langchain/agents`
- LangGraph overview: `https://docs.langchain.com/oss/python/langgraph/overview`
- LangGraph Graph API: `https://docs.langchain.com/oss/python/langgraph/graph-api`
- LangGraph persistence: `https://docs.langchain.com/oss/python/langgraph/persistence`
- LangGraph interrupts: `https://docs.langchain.com/oss/python/langgraph/interrupts`

Task-specific docs may add:

- LangChain human-in-the-loop
- LangChain short-term memory
- LangChain middleware
- LangChain context engineering
- LangChain tools
- LangChain structured output
- LangSmith observability

The AI must record reviewed URLs and current relevant findings in the task notes before coding.

## Scope

- Convert `DonnaGraph` to a real compiled LangGraph `StateGraph`.
- Preserve all existing acceptance and E2E tests.
- Keep `USE_DONNA_GRAPH=false` by default.
- Keep Telegram transport unchanged until explicitly requested.
- Keep tools allowlisted.
- Keep request-scoped DB sessions.
- Keep idempotency and durable action history.
- Add missing DB-backed DonnaGraph capability coverage.
- Prepare, but do not deploy, a safe live rollout path.

## Out Of Scope

- No deployment.
- No server changes.
- No live Telegram wiring.
- No unbounded ReAct loop.
- No dynamic tool invention.
- No V1 fallback.
- No direct DB writes from Telegram handlers.
- No feature expansion beyond closing known DonnaGraph architecture gaps.

## Completion Criteria

- DonnaGraph is a real LangGraph `StateGraph`.
- DonnaGraph compiles with a checkpointer.
- DonnaGraph supports stable `thread_id`-scoped state.
- Clarification and approval are modeled with LangGraph-compatible interrupt/resume semantics.
- Tool execution is graph-owned and allowlisted.
- Final response is graph-owned and sanitized.
- Existing acceptance/E2E/debug/secret checks pass.
- Sprint 16 handoff clearly states whether DonnaGraph is ready for a later live integration sprint.
