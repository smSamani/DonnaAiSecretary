# TASK 001 — Project Skeleton

## Objective

Create the clean V3 project/module skeleton only.

Do not implement full features.

## Allowed Files

You may create:

```text
README.md
pyproject.toml
.env.example
app/
scripts/
docs/
tests/
```

Inside `app/`, create empty or minimal modules matching:

```text
app/
  __init__.py
  main.py
  config.py
  logging.py
  security.py

  transport/
  agent/
  tools/
  graphs/
  memory/
  db/
  ai/
  presentation/
  utils/
```

Each package should include `__init__.py`.

## Forbidden Files / Actions

Do not:

- implement Telegram business logic;
- implement DB schema yet;
- implement tools yet;
- implement LangGraph workflows yet;
- add V1 fallback;
- copy old orchestration;
- commit secrets;
- hardcode Telegram token;
- hardcode DB URL.

## Required Minimal Content

### `README.md`

Must include:

- project name;
- V3 clean-agent direction;
- no V1 fallback rule;
- architecture summary;
- setup placeholder;
- beta scope.

### `.env.example`

Must include placeholder names only, for example:

```text
TELEGRAM_BOT_TOKEN=
ALLOWED_TELEGRAM_USER_IDS=
DATABASE_URL=
APP_TIMEZONE=Europe/London
LLM_PROVIDER=
LLM_MODEL_ROUTING=
LLM_MODEL_EXTRACTION=
LLM_MODEL_FINAL=
EMBEDDING_MODEL=
```

No real values.

### `app/main.py`

May contain only a minimal entrypoint placeholder.

### `pyproject.toml`

Add basic project metadata and Python version.

Do not over-pin dependencies yet unless required.

## Acceptance Criteria

- File tree exists.
- No business feature implemented.
- No V1 path exists.
- `.env.example` contains no secrets.
- Running `python -m compileall app` succeeds.
- `git diff --stat` is understandable.
- Update:
  - `sprints/sprint_01_foundation/STATUS.md`
  - `sprints/sprint_01_foundation/HANDOFF.md`

## Prompt To Use

```text
Read 00_START_HERE.md, docs/PROJECT_SOURCE_OF_TRUTH.md, docs/ARCHITECTURE_LOCK.md, docs/MODEL_INDEPENDENCE_PROTOCOL.md, and this task file.

Implement only TASK 001: Project Skeleton.

Do not implement business features.
Do not add V1 fallback.
Do not put business logic in Telegram handlers.

After changes:
- run python -m compileall app
- update Sprint 01 STATUS.md
- update Sprint 01 HANDOFF.md
- summarize changed files
```
