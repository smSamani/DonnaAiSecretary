# TASK 014 — Alembic Migrations

## Objective

Set up Alembic migrations for the V3 PostgreSQL schema.

## Depends On

- TASK 013 complete.
- `app/db/models.py` defines metadata.

## Allowed Files

```text
alembic.ini
app/db/migrations/
app/db/migrations/env.py
app/db/migrations/script.py.mako
app/db/migrations/versions/
app/db/migrations/versions/001_initial_schema.py
tests/db/test_migrations_import.py
```

## Forbidden Files / Actions

Do not:

- implement repositories;
- implement tools;
- implement Telegram logic;
- connect to production DB;
- hardcode DB URL;
- add real secrets.

## Requirements

Create an initial migration that creates:

```text
jobs
job_aliases
contacts
job_events
reminders
raw_inputs
job_chunks
conversation_timeline
durable_action_history
```

Migration must include:

- primary keys;
- foreign keys where needed;
- indexes required in TASK 013;
- JSON/JSONB fields where supported;
- UTC/timezone-capable datetime columns;
- pgvector extension preparation if dependency is available.

## pgvector Handling

If pgvector SQLAlchemy/Alembic integration is uncertain:

1. Check official docs if internet is available.
2. Prefer a safe implementation.
3. If not possible, create the schema with embedding nullable placeholder and record a `Decision Required` in `HANDOFF.md`.

Do not guess.

## Acceptance Criteria

- Alembic config exists.
- Initial migration imports.
- Migration references model/table names correctly.
- No real secrets.
- Migration is local/dev safe.
- `HANDOFF.md` notes whether pgvector is fully enabled or deferred.

## Required Checks

Run if possible:

```bash
python -m compileall app
python -m compileall app/db/migrations
pytest tests/db/test_migrations_import.py
```

If Alembic is not installed yet, document that dependency setup is pending.

## Handoff Update Required

Set next task to:

```text
TASK_015_DATABASE_SESSION.md
```
