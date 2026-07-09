# TASK 002 — Config And Environment Loading

## Objective

Implement safe configuration loading for V3.

## Depends On

TASK 001 complete.

## Allowed Files

```text
app/config.py
app/security.py
.env.example
tests/
```

## Forbidden Actions

Do not:

- connect Telegram;
- connect DB;
- implement business logic;
- add real secrets;
- log secrets.

## Requirements

Create typed settings for:

```text
TELEGRAM_BOT_TOKEN
ALLOWED_TELEGRAM_USER_IDS
DATABASE_URL
APP_TIMEZONE
LLM_PROVIDER
LLM_MODEL_ROUTING
LLM_MODEL_EXTRACTION
LLM_MODEL_FINAL
EMBEDDING_MODEL
```

Rules:

- Use environment variables.
- Real secrets never appear in code.
- Missing required values should produce a clear startup/config error.
- Add a helper to redact secret values in logs.

## Acceptance Criteria

- Config module imports successfully.
- Tests cover:
  - missing required config;
  - valid config;
  - secret redaction.
- No secret values printed in tests.
- Update STATUS and HANDOFF.
