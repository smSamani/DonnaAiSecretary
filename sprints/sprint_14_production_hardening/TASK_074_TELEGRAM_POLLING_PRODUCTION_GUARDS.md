# TASK 074 - Telegram Polling Production Guards

## Status
Complete locally.

## Goal
Harden the real Telegram polling runtime so beta/production execution is safer, avoids duplicate pollers, handles unauthorized users safely, cleans up resources on shutdown, and does not expose secrets.

## Completed
- Validates Telegram runtime config before polling starts.
- Requires at least one allowed Telegram user ID.
- Adds per-instance duplicate polling guard.
- Keeps handler registration idempotent.
- Keeps Telegram handlers transport-only.
- Rejects unauthorized text messages and callbacks before `JobHunterAgent`.
- Wraps text and callback agent execution in a per-message timeout.
- Converts handler exceptions/timeouts to safe user-facing responses.
- Avoids logging raw exception text from handlers.
- Closes bot session on shutdown.
- Keeps DB engine disposal in `app/main.py`.
- Updates production runbook with one-poller, webhook/polling, auth, shutdown, timeout, and no-secret logging guidance.

## Tests Run
- `source .venv/bin/activate && python3 -m pytest tests/transport -q` - passed.
- `source .venv/bin/activate && python3 -m pytest tests/agent tests/ai -q` - passed.
- `source .venv/bin/activate && python3 -m pytest tests/e2e/test_concurrency_multi_message.py -q` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

## Not Run
- Real Telegram polling was not started.
- No production/server process was stopped or modified.

## Next Step
Do not start TASK 075 until explicitly instructed.
