# TASK 037 — Telegram Resilience

## Objective

Add Telegram network resilience and safe operational behavior.

## Depends On

- TASK 032 complete.
- TASK 036 complete.

## Allowed Files

```text
app/transport/telegram_app.py
app/transport/telegram_delivery.py
app/logging.py
docs/TELEGRAM_RESILIENCE.md
tests/transport/test_telegram_resilience.py
```

## Forbidden Files / Actions

Do not:

- expose raw stack traces to Telegram user;
- log secrets;
- add business logic to transport;
- add V1 fallback.

## Requirements

- retry `delete_webhook(drop_pending_updates=True)` on transient failures;
- document one poller rule;
- send retries where safe;
- sanitize runtime errors;
- startup network failure should be logged clearly;
- no duplicate pollers.

## Acceptance Criteria

- retry logic tested/mocked;
- send failure handled safely;
- no secrets in logs;
- one poller rule documented;
- Telegram user receives safe failure text only.

## Required Checks

```bash
python -m compileall app
pytest tests/transport/test_telegram_resilience.py
```

## Handoff Update Required

Set next task to:

```text
TASK_038_TELEGRAM_INTEGRATION_TESTS.md
```
