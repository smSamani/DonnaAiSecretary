# TASK 066 — Real LangGraph Checkpoint Validation

## Objective

Ensure LangGraph workflows can correctly persist and restore their state using a real checkpointing backend (e.g., Postgres).

## Depends On

- TASK 065 (Database).
- `langgraph-checkpoint-postgres` dependency.

## Requirements

1. Integrate the checkpoint saver (e.g., `PostgresSaver` or similar) in the graph initialization if configured, replacing `MemorySaver` in a real run.
2. Run `scripts/debug_graph_checkpoint.py` against the real checkpoint backend.
3. Verify that threads can pause and resume successfully.

## Handoff Update Required

Set next task to:
`TASK_067_REAL_LLM_PROVIDER_VALIDATION.md`
