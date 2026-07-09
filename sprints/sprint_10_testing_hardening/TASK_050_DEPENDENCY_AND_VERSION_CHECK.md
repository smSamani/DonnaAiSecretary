# TASK 050 — Dependency And Version Check

## Objective

Create dependency/version check documentation and debug script.

## Depends On

- `pyproject.toml` exists.
- Tech stack direction exists.

## Allowed Files

```text
docs/TECH_STACK_LOCK.md
scripts/debug_dependency_versions.py
scripts/run_all_debug_checks.py
tests/scripts/test_dependency_versions.py
pyproject.toml
```

## Forbidden Files / Actions

Do not:

- blindly copy old V2 package versions;
- pin versions without smoke tests;
- add unnecessary dependencies;
- add V1 fallback.

## Requirements

Script should report installed versions for:

```text
python
langchain
langgraph
langgraph-checkpoint-postgres if installed
pydantic
pydantic-settings
sqlalchemy
alembic
aiogram
fastapi if installed
pytest
pytest-asyncio
```

## Version Rule

```text
Use latest stable versions at implementation time.
Verify official docs when unsure.
Pin exact versions only after smoke tests pass.
```

## Acceptance Criteria

- script works even when optional packages are missing;
- missing optional packages are reported clearly;
- no stack trace for missing optional dependency;
- docs state version strategy;
- run_all_debug_checks includes dependency check.

## Required Checks

```bash
python -m compileall scripts
python scripts/debug_dependency_versions.py
pytest tests/scripts/test_dependency_versions.py
```

## Handoff Update Required

Set next task to:

```text
TASK_051_RUN_ALL_DEBUG_CHECKS.md
```
