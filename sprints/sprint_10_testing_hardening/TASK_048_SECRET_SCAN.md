# TASK 048 — Secret Scan

## Objective

Create a secret scanning script and add it to debug checks.

## Depends On

- Project file tree exists.

## Allowed Files

```text
scripts/secret_scan.py
scripts/run_all_debug_checks.py
tests/scripts/test_secret_scan.py
docs/SECURITY.md
```

## Forbidden Files / Actions

Do not:

- print secrets;
- scan outside project root by default;
- add real secrets for tests;
- add V1 fallback.

## Scan For

At minimum:

```text
Telegram bot token patterns
DATABASE_URL with real credentials
API key patterns
private key blocks
SSH key path patterns
server IP with credential-like context
.env real values
OpenAI/Anthropic/Gemini-like API key patterns where recognizable
```

## Rules

- `.env.example` placeholders are allowed.
- Real `.env` should not be committed.
- False positives can be allowlisted only with explicit safe comments.
- Script output must be sanitized.

## Acceptance Criteria

- script exits nonzero on detected likely secret;
- script exits zero for clean repo;
- tests cover safe and unsafe sample files;
- run_all_debug_checks includes secret scan;
- docs/security note exists.

## Required Checks

```bash
python -m compileall scripts
pytest tests/scripts/test_secret_scan.py
python scripts/secret_scan.py
```

## Handoff Update Required

Set next task to:

```text
TASK_049_ERROR_HANDLING_AND_LOGGING.md
```
