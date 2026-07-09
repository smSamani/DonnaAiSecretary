# TASK 017 — Idempotency And Action History

## Objective

Implement durable action history and idempotency helpers.

This prevents duplicate writes when Telegram callbacks, retries, or model/tool resumes occur multiple times.

## Depends On

- TASK 013 complete.
- TASK 016 complete.

## Allowed Files

```text
app/memory/idempotency.py
app/memory/action_history.py
tests/memory/test_idempotency.py
tests/memory/test_action_history.py
```

Optional if needed:

```text
app/db/repositories.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram callbacks;
- implement reminder tool behavior beyond idempotency helpers;
- implement save-note full workflow;
- add V1 fallback.

## Requirements

Implement:

- idempotency key generation;
- deterministic key strategy using action type + user/chat/message/callback/thread/target where available;
- duplicate action lookup;
- action status lifecycle:
  - pending;
  - succeeded;
  - failed;
  - skipped_duplicate;
- before_snapshot;
- after_snapshot;
- error_summary;
- metadata.

## Suggested Functions / Classes

```text
build_idempotency_key(...)
IdempotencyService
ActionHistoryService
```

## Rules

- Keys must not include secrets.
- Keys should be stable for the same user action.
- Repeated confirmation should not create duplicate business records.
- Failed actions should be retry-safe where possible.

## Acceptance Criteria

- same input creates same key;
- different action/target creates different key;
- duplicate detection works through ActionHistoryRepository;
- action status transitions are tested;
- no Telegram dependency;
- no DB global session.

## Required Checks

```bash
python -m compileall app
pytest tests/memory/test_idempotency.py tests/memory/test_action_history.py
```

## Handoff Update Required

Set next task to:

```text
TASK_018_DB_SMOKE_TESTS.md
```
