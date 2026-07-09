# TASK 015 — Database Session

## Objective

Implement async database session management for PostgreSQL using SQLAlchemy 2.x async patterns.

## Depends On

- TASK 013 complete.
- Config task from Sprint 01 complete or config placeholders available.

## Allowed Files

```text
app/db/session.py
app/config.py
tests/db/test_session.py
```

## Forbidden Files / Actions

Do not:

- implement repositories;
- implement tools;
- implement Telegram logic;
- hardcode DB URL;
- create global mutable sessions;
- connect to production DB in tests.

## Requirements

Implement:

- async engine factory;
- async session factory;
- transaction helper/context manager;
- database URL loaded from config/env only;
- engine disposal/shutdown helper;
- safe error behavior for missing config.

## Rules

- Do not create a DB session at import time.
- Do not store sessions in graph state.
- Do not expose DB URL in logs or errors.
- Keep functions small and typed.

## Acceptance Criteria

- module imports safely without connecting to DB;
- config can create session factory when DATABASE_URL is provided;
- missing DATABASE_URL fails clearly if DB setup is requested;
- tests use sqlite/async test fallback only if PostgreSQL test DB is unavailable and document limitation;
- no real secrets.

## Required Checks

```bash
python -m compileall app
pytest tests/db/test_session.py
```

## Handoff Update Required

Set next task to:

```text
TASK_016_REPOSITORIES.md
```
