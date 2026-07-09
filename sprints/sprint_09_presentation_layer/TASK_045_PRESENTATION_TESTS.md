# TASK 045 — Presentation Tests

## Objective

Add a complete presentation test suite.

## Depends On

- TASK 039 to TASK 044 complete.

## Allowed Files

```text
tests/presentation/
scripts/debug_presentation_cards.py
scripts/run_all_debug_checks.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram network calls;
- add DB writes;
- add business logic;
- add V1 fallback.

## Required Tests

```text
cards contain required fields
cards serialize cleanly
buttons use safe payloads
no debug/internal words
no stack traces
no raw SQL
no graph/checkpoint internals
English user-facing output
```

## Internal Words To Guard Against

At minimum, user-facing card tests should reject obvious internals:

```text
traceback
stack trace
raw sql
checkpoint
graph node
langgraph state
semantic memory saved
debug
v1
```

Use judgment. Do not block legitimate user-facing words if needed, but default to clean UX.

## Debug Script

Add:

```text
scripts/debug_presentation_cards.py
```

It should print sample cards for manual review.

## Acceptance Criteria

- presentation test suite passes;
- debug script works;
- run_all_debug_checks includes presentation tests;
- no Telegram dependency.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/presentation
python scripts/debug_presentation_cards.py
python scripts/run_all_debug_checks.py
```

## Handoff Update Required

Mark Sprint 09 complete.

Set next sprint to:

```text
sprints/sprint_10_testing_hardening
```

Set next task to:

```text
sprints/sprint_10_testing_hardening/TASK_046_CONTEXT_SWITCH_TEST_SUITE.md
```
