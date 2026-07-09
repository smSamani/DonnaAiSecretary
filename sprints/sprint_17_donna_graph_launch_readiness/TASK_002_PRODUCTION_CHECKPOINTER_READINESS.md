# TASK 002 - Production Checkpointer Readiness

## Status

Completed on 2026-07-08.

## Official Docs Review

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`

Key findings:

- Checkpointers persist thread-scoped graph state for short-term memory, human-in-the-loop workflows, time travel, and fault tolerance.
- Stores are for cross-thread application data and are not a replacement for checkpointers.
- `InMemorySaver` / `MemorySaver` do not survive process restarts and are not production-grade.
- Persistent savers such as `PostgresSaver` / `AsyncPostgresSaver` are required for production interrupt/resume.
- Persistent saver `thread_id` values must stay under 255 characters.
- Interrupt resume must reuse the same `configurable.thread_id`.

## Goal

Validate and document a launch-safe production checkpointer strategy for DonnaGraph.

DonnaGraph cannot be launch-ready if interrupted reminder workflows only survive inside process memory. This task must prove or document how DonnaGraph state survives process restart and resumes safely.

## Mandatory Pre-Implementation Web Research

Before making implementation decisions or writing code, the AI must perform real-time web review of the latest official LangChain/LangGraph documentation.

Required official references:

- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`

The AI must record:

- URLs reviewed;
- date/time of review;
- current checkpointer/store guidance;
- current `thread_id` requirements;
- current Postgres saver setup requirements;
- any warnings about `InMemorySaver`, `PostgresSaver`, or `AsyncPostgresSaver`.

## Official Docs Concepts To Apply

- Checkpointers persist thread-scoped graph state.
- Stores persist cross-thread long-term data.
- Production workflows with interrupts need durable checkpointers.
- `InMemorySaver` is not restart-safe.
- `thread_id` values must be stable and short enough for persistent saver limits.

## Local Files To Inspect

- `app/graphs/checkpointing.py`
- `app/graphs/donna_graph.py`
- `app/main.py`
- `scripts/test_postgres_saver.py`
- `tests/e2e/test_donna_graph_checkpoint_interrupts.py`
- `tests/e2e/test_donna_graph_persistence.py`
- `docs/DONNA_LANGGRAPH_ROLLOUT_READINESS.md`

## Work Required

1. Inspect existing V3 checkpoint saver setup.
2. Decide the smallest safe way for DonnaGraph to accept the production checkpointer.
3. Ensure DonnaGraph uses stable `configurable.thread_id`.
4. Add or update tests proving DonnaGraph can run with an injected checkpointer.
5. If local Postgres is available, validate `AsyncPostgresSaver`.
6. If Postgres is not available locally, document exactly what was skipped and why.
7. Update rollout docs with the chosen checkpointer path.

## Work Completed

- Confirmed `app.graphs.checkpointing.get_checkpoint_saver()` already prefers `AsyncPostgresSaver` when `DATABASE_URL` or `LANGGRAPH_CHECKPOINT_DATABASE_URL` points to Postgres.
- Confirmed DonnaGraph accepts injected checkpointers.
- Updated `JobHunterAgent` to accept `donna_graph_checkpointer`.
- Updated the DonnaGraph adapter path to pass the injected checkpointer into `create_donna_graph_test_harness(...)`.
- Updated `app/main.py` to pass the existing process LangGraph checkpointer into `JobHunterAgent`.
- Added adapter regression coverage proving the injected checkpointer is passed into DonnaGraph.
- Added regression coverage proving DonnaGraph thread IDs are capped at the persistent saver limit.
- Confirmed production path:
  - server process opens `get_checkpoint_saver()`;
  - if Postgres is configured, `AsyncPostgresSaver` is used and setup is run;
  - all workflow graphs and DonnaGraph adapter receive the same saver;
  - DonnaGraph uses stable `configurable.thread_id` values capped to 255 chars.

## Acceptance Criteria

- DonnaGraph production checkpointer path is explicit.
- A test proves injected checkpointer behavior still works.
- Thread IDs are verified to stay under persistent saver limits.
- Restart-survival expectations are documented.
- No live Telegram wiring.
- No server deployment.

## Validation Result

- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_checkpoint_interrupts.py -q` - passed, 3 passed.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_persistence.py -q` - passed, 3 passed.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 8 passed.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed, no secrets detected.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed, all debug checks passed.

## Notes

Local Postgres-specific restart survival was not run in this task because the local development environment uses SQLite/debug DB paths. The production code path for `AsyncPostgresSaver` is already present in `get_checkpoint_saver()` and is now wired through to DonnaGraph. Server-side verification belongs to TASK 006.

## Validation

Run targeted checks first:

```bash
source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_checkpoint_interrupts.py -q
source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_persistence.py -q
source .venv/bin/activate && python3 scripts/secret_scan.py
```

Run full checks after changes:

```bash
source .venv/bin/activate && python3 scripts/run_all_debug_checks.py
```

## Stop Condition

Stop after production checkpointer readiness is documented and validated locally. Do not deploy.
