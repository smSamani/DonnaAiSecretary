# TASK 064 — Install Real Dependencies

## Objective

Identify and install all real dependencies required for V3 Beta runtime, moving away from simulated/optional imports.

## Depends On

- Python environment setup.
- `pyproject.toml` / `requirements.txt` / `uv` usage.

## Allowed Files

- `pyproject.toml`
- `requirements.txt`
- `app/requirements.txt` (if applicable)
- `.venv` / Python dependencies
- `scripts/debug_dependency_versions.py`

## Forbidden Files / Actions

- Do not redesign the project's dependency management approach.
- Do not introduce V1 legacy dependencies.

## Requirements

1. Verify missing packages from `debug_dependency_versions.py` (e.g. `langchain`, `langgraph`, `langgraph-checkpoint-postgres`, `pydantic`, `sqlalchemy`, `alembic`, `aiogram`, `pytest`, etc.).
2. Add them properly to the project configuration (`pyproject.toml` or `requirements.txt`).
3. Install them into the environment.
4. Re-run `python3 scripts/debug_dependency_versions.py` and ensure they are all present.

## Handoff Update Required

Set next task to:
`TASK_065_REAL_POSTGRES_PGVECTOR_VALIDATION.md`
