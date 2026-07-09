# TASK 072 - Production Agent Dispatch Hardening

## Status
Complete locally.

## Goal
Harden `JobHunterAgent` routing and dispatch for production safety without changing the controlled architecture.

## Completed
- `AgentRouter` validates route outputs against the known intent allowlist.
- Unknown or arbitrary LLM intents map to `unsupported`.
- Low-confidence routes return safe clarification without executing tools.
- Unsupported requests do not call tools or graphs.
- `JobHunterAgent` dispatch branches are explicit and test-covered.
- `list_inventory` is a known explicit branch wired to `ListOpenApplicationsTool`.
- Unknown reminder callback action codes no longer default to `mark_done`.

## Architecture Preserved
- No unbounded ReAct.
- No dynamic tool invention.
- No V1 fallback.
- No business logic added to Telegram handlers.
- No direct DB writes from Telegram handlers.

## Tests Run
- `source .venv/bin/activate && python3 -m pytest tests/agent tests/ai -q` - passed.
- `source .venv/bin/activate && python3 scripts/debug_llm_router.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

## Next Step
Do not start TASK 073 until explicitly instructed.
