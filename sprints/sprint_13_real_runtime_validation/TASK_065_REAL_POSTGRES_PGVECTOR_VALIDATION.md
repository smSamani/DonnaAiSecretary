# TASK 065 — Real Postgres pgvector Validation

## Objective

Ensure the application can connect to a real PostgreSQL database with the pgvector extension installed, and successfully initialize/run migrations.

## Depends On

- Real `SQLAlchemy`, `Alembic`, `psycopg2`/`asyncpg` dependencies installed (TASK 064).
- Valid `.env` or configuration.

## Requirements

1. Provide instructions or a script to spin up a real Postgres+pgvector database (e.g., via Docker).
2. Configure `.env` to point to it.
3. Run `alembic upgrade head`.
4. Validate connection using `python3 scripts/debug_db_connection.py` and `python3 scripts/debug_repository_smoke.py`.
5. Ensure `TimelineEvent` and `ApplicationNote` schema logic works on a real DB.

## Handoff Update Required

Set next task to:
`TASK_066_REAL_LANGGRAPH_CHECKPOINT_VALIDATION.md`
