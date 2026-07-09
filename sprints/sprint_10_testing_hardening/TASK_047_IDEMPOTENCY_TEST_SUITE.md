# TASK 047 — Idempotency Test Suite

## Objective

Create a comprehensive test suite proving retry-safe writes.

## Depends On

- Idempotency service implemented.
- Action history implemented.
- Save note and reminder tools implemented.

## Allowed Files

```text
tests/memory/test_idempotency_suite.py
tests/integration/test_idempotent_writes.py
scripts/debug_idempotency.py
scripts/run_all_debug_checks.py
```

## Forbidden Files / Actions

Do not:

- add Telegram network calls;
- add new product features;
- add V1 fallback.

## Required Test Cases

```text
same save callback twice = one DB write
same reminder confirmation twice = one reminder
same mark done twice = stable done state
failed action can retry safely
different targets create different idempotency keys
same callback data creates same idempotency key
```

## Required Debug Script

```text
scripts/debug_idempotency.py
```

Should show:

- generated key;
- first action result;
- duplicate action result;
- action history status.

No secrets.

## Acceptance Criteria

- duplicate writes are prevented;
- action history records duplicate/skipped behavior;
- failed actions can retry when safe;
- tests pass.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/memory/test_idempotency_suite.py tests/integration/test_idempotent_writes.py
python scripts/debug_idempotency.py
```

## Handoff Update Required

Set next task to:

```text
TASK_048_SECRET_SCAN.md
```
