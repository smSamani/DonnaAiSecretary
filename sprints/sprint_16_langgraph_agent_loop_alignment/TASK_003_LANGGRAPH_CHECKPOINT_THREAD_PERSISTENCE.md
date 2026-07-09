# TASK 003 - LangGraph Checkpoint Thread Persistence

## Status

Completed.

Completed on 2026-07-08.

Official docs reviewed before implementation:

- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/checkpointers`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langchain/short-term-memory`

Implementation notes:

- DonnaGraph now defaults to a LangGraph `InMemorySaver` when no checkpointer is injected.
- DonnaGraph accepts injected checkpointers for tests/future production wiring.
- Message and callback graph invocations use stable `configurable.thread_id`.
- `pending_clarifications` remains an index for locating pending workflow/thread context.
- Checkpoint state now carries pending workflow data across separate local harness instances.
- Added `tests/e2e/test_donna_graph_checkpoint_interrupts.py`.

## Goal

Move DonnaGraph thread continuity from manual harness persistence toward official LangGraph checkpointer-based thread state while preserving the existing DB index for callback lookup.

## Mandatory Pre-Implementation Web Research

Before editing code, the AI must perform real-time official docs review.

Required official references:

- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langchain/short-term-memory`

The AI must record:

- How current docs describe checkpointers.
- How current docs describe stores.
- How `thread_id` scopes graph state.
- Recommended local and production checkpointer options.

## Official Docs Concepts To Apply

- Checkpointer persists graph state snapshots.
- Store persists cross-thread long-term data.
- `thread_id` scopes short-term conversation state.
- Human-in-the-loop and fault tolerance depend on checkpointing.

## Local Files To Inspect

- `app/graphs/donna_graph.py`
- `app/graphs/checkpointing.py`
- `app/db/models.py`
- `app/db/repositories.py`
- `tests/e2e/test_donna_graph_persistence.py`
- `scripts/debug_graph_checkpoint.py`
- `scripts/test_postgres_saver.py`

## Work Required

1. Compile DonnaGraph with a checkpointer.
2. Use `config={"configurable": {"thread_id": ...}}` for DonnaGraph invocation.
3. Keep `pending_clarifications` only as an index for finding graph thread ids from chat/callback context.
4. Ensure graph state, not only DB metadata, carries:
   - pending workflow
   - normalized task/date/datetime
   - tool observations
   - final response
   - approval state
5. Preserve current cross-request/session tests.
6. Add tests proving checkpoint state survives separate graph invocations with same thread id.

## Acceptance Criteria

- DonnaGraph accepts and uses a LangGraph `thread_id`.
- DonnaGraph state is restored through the checkpointer.
- `pending_clarifications` remains an index, not the source of all graph state.
- Existing persistent-state E2E tests pass.
- New checkpoint-specific tests pass.

## Validation

Run:

```bash
source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_persistence.py -q
source .venv/bin/activate && python3 -m pytest tests/graphs -q
source .venv/bin/activate && python3 scripts/debug_graph_checkpoint.py
source .venv/bin/activate && python3 scripts/secret_scan.py
```

## Stop Condition

Stop after checkpoint-backed thread state is proven locally. Do not wire Telegram.
