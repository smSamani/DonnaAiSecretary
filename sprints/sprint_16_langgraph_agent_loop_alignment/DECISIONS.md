# Sprint 16 Decisions

## Decision 001 - Convert Harness Before Adding Features

Do not continue adding new DonnaGraph capabilities while `app/graphs/donna_graph.py` remains a custom harness.

Rationale:

- Official LangChain docs define an agent as model-plus-harness around a model/tool loop.
- Official LangGraph docs define durable stateful orchestration through graphs, state, nodes, edges, persistence, and interrupts.
- The current DonnaGraph file imitates a graph shape but does not use `StateGraph`, `add_node`, `add_edge`, `add_conditional_edges`, `compile`, checkpointers, or LangGraph interrupts.

## Decision 002 - Preserve Controlled Architecture

The Sprint 16 target is a controlled LangGraph agent loop, not unbounded ReAct.

Allowed:

- Bounded planner/tool/reflection loop.
- Explicit allowlisted tools.
- Conditional graph edges.
- Human approval interrupts.
- Deterministic guardrails.

Disallowed:

- Dynamic tool invention.
- Infinite or unbounded ReAct loop.
- V1 fallback.
- Direct DB writes from Telegram handlers.
- Turning Telegram handlers into business logic.

## Decision 003 - Use Existing Tests As Contract

Existing acceptance, DB-backed E2E, persistence E2E, adapter E2E, debug checks, and secret scan must remain the contract during conversion.

Do not weaken assertions to make the graph conversion pass.
