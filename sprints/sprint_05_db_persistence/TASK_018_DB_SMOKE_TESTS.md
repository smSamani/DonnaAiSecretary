# TASK 018 — DB Smoke Tests

## Objective

Add database smoke tests and debug scripts for the persistence layer.

## Depends On

- TASK 013 complete.
- TASK 014 complete if migrations are available.
- TASK 015 complete.
- TASK 016 complete.
- TASK 017 complete.

## Allowed Files

```text
tests/db/
tests/memory/
scripts/debug_db_connection.py
scripts/debug_db_models.py
scripts/debug_repository_smoke.py
scripts/run_all_debug_checks.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram integration;
- implement new tools;
- connect to production DB;
- expose real DB URL.

## Required Tests / Checks

Add or update checks for:

```text
model imports
table metadata creation
migration import
session factory creation
repository create/read
idempotency duplicate prevention
reminder create/mark done persistence
action history lifecycle
```

## Debug Scripts

### `scripts/debug_db_connection.py`

Should:

- load config;
- connect to configured dev DB only;
- run simple SELECT 1;
- print sanitized result;
- never print DB URL.

### `scripts/debug_db_models.py`

Should:

- import all models;
- list table names;
- confirm required tables exist.

### `scripts/debug_repository_smoke.py`

Should:

- create a test job;
- create a reminder;
- mark reminder done;
- create action history;
- clean up if using real dev DB.

If no DB is configured, it should exit with a clear non-secret message.

## Acceptance Criteria

- smoke scripts exist;
- tests run or limitations documented;
- `scripts/run_all_debug_checks.py` includes DB smoke checks where safe;
- no production DB assumptions;
- no secrets printed.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/db tests/memory
python scripts/run_all_debug_checks.py
```

## Handoff Update Required

Mark Sprint 05 complete when all tasks pass.

Set next sprint to:

```text
sprints/sprint_06_real_tool_integration
```

Set next task to:

```text
sprints/sprint_06_real_tool_integration/TASK_019_READ_APPLICATION_MEMORY_TOOL.md
```
