# Sprint 05 — Database Persistence

## Goal

Implement the real PostgreSQL persistence layer for V3. PostgreSQL becomes the durable business source of truth, while LangGraph checkpoints remain workflow state only.

## Sprint Success Criteria

- All sprint tasks are complete.
- Required tests/checks pass.
- `STATUS.md` and `HANDOFF.md` are updated after every task.
- No V1 fallback is introduced.
- Architecture lock remains respected.
- Any durable decision is recorded in `DECISIONS.md`.

## Task List

- `TASK_013_DATABASE_MODELS.md`
- `TASK_014_ALEMBIC_MIGRATIONS.md`
- `TASK_015_DATABASE_SESSION.md`
- `TASK_016_REPOSITORIES.md`
- `TASK_017_IDEMPOTENCY_AND_ACTION_HISTORY.md`
- `TASK_018_DB_SMOKE_TESTS.md`

## Rules

- Implement only the current task.
- Do not redesign architecture.
- Do not expand scope.
- Respect allowed/forbidden files in each task.
- Use official docs if API/version details are unclear.
- If blocked, write `Decision Required` instead of guessing.
