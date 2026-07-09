# TASK 051 — Run All Debug Checks

## Objective

Create or update a single debug/check command that validates the V3 beta foundation.

## Depends On

- Prior Sprint 10 tasks complete.
- Existing scripts available.

## Allowed Files

```text
scripts/run_all_debug_checks.py
tests/scripts/test_run_all_debug_checks.py
docs/TESTING.md
```

## Forbidden Files / Actions

Do not:

- require production DB;
- require real Telegram token;
- expose secrets;
- add V1 fallback.

## Required Checks

`run_all_debug_checks.py` should run or orchestrate:

```text
compileall
pytest
secret scan
DB smoke if configured
dependency check
graph smoke
presentation smoke
Telegram dry-run if available
```

## Behavior

- clear pass/fail output;
- sanitized errors;
- skip optional checks with clear explanation if config missing;
- nonzero exit for real failures;
- no real Telegram network calls unless explicitly enabled.

## Acceptance Criteria

- script runs locally;
- script includes all safe checks;
- docs/TESTING.md explains how to run it;
- tests validate command list or behavior;
- no secrets.

## Required Checks

```bash
python scripts/run_all_debug_checks.py
pytest tests/scripts/test_run_all_debug_checks.py
```

## Handoff Update Required

Mark Sprint 10 complete.

Set next sprint to:

```text
sprints/sprint_11_beta_integration
```

Set next task to:

```text
sprints/sprint_11_beta_integration/TASK_052_END_TO_END_SAVE_NOTE.md
```
