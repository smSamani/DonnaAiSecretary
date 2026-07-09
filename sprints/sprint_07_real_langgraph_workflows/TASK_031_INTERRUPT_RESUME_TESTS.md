# TASK 031 — Interrupt Resume Tests

## Objective

Add tests proving LangGraph interrupt/resume behavior works across core workflows.

## Depends On

- TASK 026 complete.
- TASK 027 complete.
- TASK 028 complete.
- TASK 029 complete.
- TASK 030 complete.

## Allowed Files

```text
tests/graphs/test_interrupt_resume.py
tests/integration/test_graph_workflows.py
scripts/debug_graph_checkpoint.py
scripts/run_all_debug_checks.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram integration;
- add new product features;
- add V1 fallback.

## Required Test Cases

```text
missing reminder time
confirmation button
cancel button
company mismatch clarification
ambiguous reminder target
resume after checkpoint/restart if testable
duplicate resume does not duplicate write
```

## Debug Script

Add or update:

```text
scripts/debug_graph_checkpoint.py
```

Should:

- create a minimal interrupted graph;
- persist checkpoint if configured;
- resume with test input;
- print sanitized result.

## Acceptance Criteria

- interrupt tests pass;
- resume tests pass where supported;
- idempotency holds during resume;
- run_all_debug_checks includes graph checkpoint smoke test;
- limitations documented if checkpoint backend is not configured.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/graphs tests/integration/test_graph_workflows.py
python scripts/run_all_debug_checks.py
```

## Handoff Update Required

Mark Sprint 07 complete.

Set next sprint to:

```text
sprints/sprint_08_telegram_integration
```

Set next task to:

```text
sprints/sprint_08_telegram_integration/TASK_032_TELEGRAM_APP_STARTUP.md
```
