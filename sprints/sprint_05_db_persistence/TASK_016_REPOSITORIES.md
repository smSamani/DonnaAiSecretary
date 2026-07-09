# TASK 016 — Repositories

## Objective

Create repository classes for safe, typed DB reads/writes.

Tools must use repositories instead of direct DB session manipulation.

## Depends On

- TASK 013 complete.
- TASK 015 complete.

## Allowed Files

```text
app/db/repositories.py
tests/db/test_repositories.py
```

Optional if needed:

```text
app/db/models.py
```

## Forbidden Files / Actions

Do not:

- implement tools;
- implement Agent routing;
- implement Telegram logic;
- add business workflow decisions inside repositories;
- add V1 fallback.

## Required Repositories

Implement:

```text
JobRepository
ContactRepository
ReminderRepository
TimelineRepository
ActionHistoryRepository
RawInputRepository
SemanticChunkRepository
```

## Required Methods

### JobRepository

- create_job
- find_by_company_name
- find_by_company_and_role
- update_job
- list_open_jobs

### ContactRepository

- create_contact
- list_for_job
- update_contact

### ReminderRepository

- create_reminder
- get_reminder
- mark_done
- cancel_reminder
- list_pending
- list_for_job

### TimelineRepository

- record_turn
- find_recent
- find_by_message_id

### ActionHistoryRepository

- create_pending
- mark_succeeded
- mark_failed
- find_by_idempotency_key

### RawInputRepository

- create_raw_input
- get_raw_input

### SemanticChunkRepository

- create_chunk
- list_for_job
- search placeholder or interface only if vector search is not implemented yet

## Rules

Repositories:

- accept an explicit `AsyncSession`;
- do not create their own global sessions;
- do not format Telegram messages;
- do not call LLMs;
- do not make product decisions;
- are safe to unit test.

## Acceptance Criteria

- repositories import successfully;
- repository methods are typed;
- basic create/read tests pass where test DB is available;
- no direct DB writes from tools yet in this task;
- no business logic hidden in repositories.

## Required Checks

```bash
python -m compileall app
pytest tests/db/test_repositories.py
```

If DB test infra is not ready, add import/unit tests and document the integration gap.

## Handoff Update Required

Set next task to:

```text
TASK_017_IDEMPOTENCY_AND_ACTION_HISTORY.md
```
