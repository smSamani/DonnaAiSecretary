# Testing & Validation

This project relies on a comprehensive suite of tests and debug scripts that execute sequentially.

## Running Checks

To run the entire suite locally before committing, execute:
```bash
python3 scripts/run_all_debug_checks.py
```

This orchestrated script will run:
1. `compileall` on `app`, `tests`, and `scripts`
2. `pytest` unit tests (run via `unittest discover`)
3. Safe DB Smoke Tests (skipped if unconfigured)
4. Safe Graph Smoke Tests (skipped if unconfigured)
5. Presentation and Payload Serialization Tests
6. Secret Scanner
7. Dependency Version Check

Do not push code if `run_all_debug_checks.py` fails.

## Test Boundaries

- **Unit tests** use `unittest.mock` for external IO (DB, AI, Telegram).
- **Debug scripts** safely exercise live configuration only when available.
