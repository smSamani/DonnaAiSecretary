# TASK 003 — Base Test Structure

## Objective

Create test structure and smoke tests.

## Allowed Files

```text
tests/
scripts/
pyproject.toml
```

## Requirements

Add:

```text
tests/test_project_imports.py
scripts/run_all_debug_checks.py
```

Smoke tests:

- import `app`;
- import core packages;
- compile modules;
- confirm no obvious V1 module/path exists.

## Acceptance Criteria

- tests run locally;
- smoke script runs;
- no business logic added;
- update STATUS and HANDOFF.
