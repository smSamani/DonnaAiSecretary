# TASK 032 — Telegram App Startup

## Objective

Implement Telegram application startup for V3 beta using aiogram 3.x polling mode.

## Depends On

- Config available.
- Agent skeleton available.
- Telegram token config exists.

## Allowed Files

```text
app/transport/telegram_app.py
app/main.py
app/config.py
tests/transport/test_telegram_app.py
```

## Forbidden Files / Actions

Do not:

- implement business logic in Telegram startup;
- add DB writes;
- implement handlers beyond minimal registration;
- run webhook and polling together;
- add V1 fallback;
- hardcode bot token.

## Requirements

Implement:

- bot/dispatcher setup;
- polling mode startup;
- webhook deletion before polling where configured;
- startup/shutdown hooks;
- allowed user auth config loaded but enforcement can be in handler task;
- clean shutdown;
- sanitized logging.

## Rules

- No real token in code.
- No side effects at import time.
- `main.py` can call startup only under `if __name__ == "__main__"` or equivalent.
- Polling for beta; webhook later if needed.

## Acceptance Criteria

- module imports without token;
- startup can be constructed with config;
- no polling starts during tests/import;
- no business decisions;
- no V1.

## Required Checks

```bash
python -m compileall app
pytest tests/transport/test_telegram_app.py
```

## Handoff Update Required

Set next task to:

```text
TASK_033_TELEGRAM_HANDLERS_TRANSPORT_ONLY.md
```
