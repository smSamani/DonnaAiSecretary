# TASK 002 - Convert DonnaGraph Harness To Real LangGraph StateGraph

## Status

Completed.

Completed on 2026-07-08.

Output:

- Converted `app/graphs/donna_graph.py` local harness orchestration to compiled LangGraph `StateGraph` apps.
- Preserved `create_donna_graph_test_harness(...)`.
- Added `create_donna_graph_app(...)` and `create_donna_graph(...)` exports.
- Preserved existing local acceptance and DB-backed DonnaGraph behavior.

## Goal

Convert `app/graphs/donna_graph.py` from a custom Python harness into a real LangGraph `StateGraph` while preserving all existing DonnaGraph acceptance and E2E behavior.

## Mandatory Pre-Implementation Web Research

Before editing code, the AI must perform a real-time web search or direct web review of official LangGraph docs.

Required official references:

- `https://docs.langchain.com/oss/python/langgraph/overview`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langgraph/persistence`

The AI must record:

- URLs reviewed.
- Date/time of review.
- Current examples for `StateGraph`, `START`, `END`, `add_node`, `add_edge`, `add_conditional_edges`, and `compile`.
- Any version-specific notes from the current docs.

## Official Docs Concepts To Apply

- Define graph state first.
- Add nodes.
- Add edges.
- Add conditional edges for routing.
- Compile the graph before invoking.
- Use checkpointers at compile time for durable execution.

## Local Files To Inspect

- `app/graphs/donna_graph.py`
- `app/graphs/reminder_graph.py`
- `app/graphs/reminder_action_graph.py`
- `app/graphs/save_note_graph.py`
- `app/graphs/read_memory_graph.py`
- `app/graphs/workflow_runner.py`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`
- `tests/e2e/test_donna_graph_db_tools.py`
- `tests/e2e/test_donna_graph_persistence.py`

## Work Required

1. Preserve existing public test harness export:
   - `create_donna_graph_test_harness(...)`
2. Add a real graph builder/export, for example:
   - `create_donna_graph(...)`
   - `create_donna_graph_app(...)`
3. Convert current helper functions into graph nodes:
   - input normalization
   - context retrieval
   - planner
   - clarification
   - approval
   - tool execution
   - observation
   - final response
   - persistence
4. Add conditional edges for:
   - conversational response
   - unsupported
   - missing info
   - approval required
   - tool required
   - completed response
5. Compile the graph.
6. Keep `USE_DONNA_GRAPH=false` by default.
7. Do not add new behavior beyond preserving existing behavior.

## Architecture Constraints

- No unbounded ReAct.
- No dynamic tool invention.
- No V1 fallback.
- Tools remain allowlisted.
- Tool execution remains graph-owned.
- Telegram remains untouched.

## Acceptance Criteria

- `app/graphs/donna_graph.py` imports and uses `StateGraph`.
- The graph uses nodes and edges instead of top-level `if/elif` orchestration.
- Graph compiles successfully.
- Existing acceptance tests still pass.
- Existing DB-backed DonnaGraph tests still pass.
- No tests are weakened.

## Validation

Run:

```bash
source .venv/bin/activate && python3 -m pytest tests/acceptance -q
source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_db_tools.py -q
source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_persistence.py -q
source .venv/bin/activate && python3 scripts/secret_scan.py
```

Run full debug checks only after targeted tests pass:

```bash
source .venv/bin/activate && python3 scripts/run_all_debug_checks.py
```

## Stop Condition

Stop after DonnaGraph is a compiled LangGraph graph and tests pass. Do not add new capabilities.
