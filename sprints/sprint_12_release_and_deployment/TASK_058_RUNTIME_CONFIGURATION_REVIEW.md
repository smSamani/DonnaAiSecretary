# TASK 058 — Runtime Configuration Review

## Objective

Review and finalize runtime configuration for V3 beta.

## Depends On

- Config implementation complete.
- Telegram/DB/AI components integrated.

## Allowed Files

```text
.env.example
app/config.py
docs/RUNTIME_CONFIGURATION.md
tests/test_config.py
```

## Forbidden Files / Actions

Do not:

- commit real `.env`;
- add secrets;
- hardcode tokens;
- add V1 fallback.

## Required Config Areas

Review:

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
LANGGRAPH_CHECKPOINT_DATABASE_URL if separate
LOG_LEVEL
ENVIRONMENT
```

## Requirements

- `.env.example` complete;
- required envs validated;
- optional envs documented;
- secrets redacted in logs;
- timezone defaults to Europe/London;
- model provider config is flexible.

## Acceptance Criteria

- config tests pass;
- docs explain each env var;
- no real secrets;
- beta can start with documented env.

## Required Checks

```bash
python -m compileall app
pytest tests/test_config.py
python scripts/secret_scan.py
```

## Handoff Update Required

Set next task to:

```text
TASK_059_HEALTH_CHECKS.md
```
