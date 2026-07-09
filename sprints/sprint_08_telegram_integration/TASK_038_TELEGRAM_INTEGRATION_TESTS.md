# TASK 038 — Telegram Integration Tests

## Objective

Add integration tests for Telegram transport behavior.

## Depends On

- TASK 032 to TASK 037 complete.

## Allowed Files

```text
tests/integration/test_telegram_transport.py
tests/transport/
scripts/debug_telegram_delivery.py
scripts/run_all_debug_checks.py
```

## Forbidden Files / Actions

Do not:

- call real Telegram API in tests;
- require real bot token;
- add business logic to transport;
- add V1 fallback.

## Required Tests

```text
handler transport-only
text update maps to AgentRequest
callback maps to AgentRequest
reply context preserved
delivery sends card/buttons
unauthorized user rejected
temporary cleanup called
safe error output
```

## Debug Script

Add/update:

```text
scripts/debug_telegram_delivery.py
```

Should use mocks or dry-run mode only unless real token is explicitly configured.

## Acceptance Criteria

- tests pass without real Telegram token;
- no real network calls in unit tests;
- run_all_debug_checks includes Telegram dry-run tests;
- transport remains business-logic-free.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/transport tests/integration/test_telegram_transport.py
python scripts/run_all_debug_checks.py
```

## Handoff Update Required

Mark Sprint 08 complete.

Set next sprint to:

```text
sprints/sprint_09_presentation_layer
```

Set next task to:

```text
sprints/sprint_09_presentation_layer/TASK_039_CARD_PAYLOAD_CONTRACT.md
```
