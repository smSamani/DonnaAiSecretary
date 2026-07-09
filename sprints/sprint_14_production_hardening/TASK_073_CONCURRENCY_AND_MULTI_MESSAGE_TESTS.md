# TASK 073 - Concurrency and Multi-Message Tests

## Status
Complete locally.

## Goal
Prove V3 runtime behavior is safe under concurrent Telegram-like messages without shared DB session conflicts, poisoned graph state, duplicate unsafe writes, or cross-user/context leakage.

## Completed
- Added deterministic local concurrency tests in `tests/e2e/test_concurrency_multi_message.py`.
- Covered:
  - two save-note requests at the same time;
  - two create-reminder requests at the same time;
  - save-note and read-memory in parallel;
  - reminder create and reminder-action in parallel;
  - duplicate callback while the first action is still running;
  - one failed request does not poison another session;
  - two users/chats do not leak active context;
  - same user with different explicit companies respects explicit company over active context;
  - concurrent unsupported/low-confidence requests do not call tools;
  - independent sessions for concurrent DB writes.
- Fixed a duplicate callback race by enforcing unique durable idempotency keys.
- Added migration `02_unique_action_idempotency`.

## Tests Run
- `source .venv/bin/activate && python3 -m pytest tests/tools/test_request_scoped_sessions.py -q` - passed.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_concurrency_multi_message.py -q` - passed.
- `source .venv/bin/activate && python3 -m pytest tests/agent tests/ai -q` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

## Next Step
Do not start TASK 074 until explicitly instructed.
