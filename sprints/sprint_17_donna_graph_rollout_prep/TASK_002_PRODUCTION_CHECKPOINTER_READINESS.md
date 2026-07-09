# TASK 002 - Production Checkpointer Readiness

## Status

Not started.

## Goal

Validate and document the production-grade DonnaGraph checkpointer strategy before any live Telegram wiring.

## Mandatory Official Docs Review

Before implementation, review:

- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- official LangGraph checkpointer/Postgres saver docs or API reference if needed.

Record reviewed URLs, date/time, and findings before coding.

## Context

TASK 001 validated DonnaGraph native interrupt/resume under Python 3.11+ with `InMemorySaver`.

Live rollout still needs durable checkpoint persistence. Existing V3 workflows use `app.graphs.checkpointing.get_checkpoint_saver()` and can use `AsyncPostgresSaver`, but DonnaGraph local harness currently defaults to `InMemorySaver` and uses `pending_clarifications` as a compatibility state adapter.

## Work Required

1. Inspect existing checkpointing code:
   - `app/graphs/checkpointing.py`
   - `scripts/test_postgres_saver.py`
   - `app/main.py`
   - `app/graphs/donna_graph.py`
2. Decide the smallest safe production checkpointer integration path for DonnaGraph.
3. Add local tests or debug checks where possible.
4. Do not require live Telegram.
5. Do not deploy.
6. Do not enable `USE_DONNA_GRAPH` by default.

## Acceptance Criteria

- Production checkpointer path is documented.
- Local test/debug coverage proves DonnaGraph can accept an injected checkpointer.
- If Postgres validation depends on environment-specific `DATABASE_URL`, document whether it was run, skipped, or blocked.
- No live runtime behavior changes.

## Validation

Prefer targeted tests first:

```bash
source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_checkpoint_interrupts.py -q
source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_persistence.py -q
source .venv/bin/activate && python3 scripts/secret_scan.py
```

Run broader checks only after code/docs changes:

```bash
source .venv/bin/activate && python3 scripts/run_all_debug_checks.py
```
