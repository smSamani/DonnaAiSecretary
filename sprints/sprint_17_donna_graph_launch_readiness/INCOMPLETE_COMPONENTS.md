# Sprint 17 Incomplete And Missing Components

This file tracks the exact components still missing before launch readiness.

## Completed Before Sprint 17

1. V3 infrastructure exists.
2. Request-scoped DB sessions are implemented.
3. Idempotency is implemented for durable actions.
4. Telegram production guards exist.
5. DonnaGraph is a real compiled LangGraph `StateGraph`.
6. DonnaGraph local acceptance tests pass.
7. DonnaGraph local DB-backed tests pass.
8. `JobHunterAgent` has a disabled-by-default DonnaGraph adapter.

## Completed In Sprint 17

1. Python 3.11 native LangGraph interrupt/resume validation.

## Remaining Before Launch

1. Production DonnaGraph checkpointer readiness.
2. Server runtime alignment with Python 3.11+ and pinned/current dependency expectations.
3. Production wiring behind `USE_DONNA_GRAPH` without default behavior change.
4. Server dry-run with DonnaGraph disabled.
5. Server deterministic DonnaGraph validation.
6. Controlled live beta enablement.
7. Live beta acceptance test pass.
8. Rollback verification.
9. Final launch readiness report.

## Known Technical Debt That Should Not Block Launch Alone

1. Reminder Edit Time asks for a new time but does not yet complete a durable edit-time update workflow.
2. LangSmith tracing is optional per project tech stack, but launch docs should explain how to enable it.
3. Dependency pinning is incomplete in `pyproject.toml`; Sprint 17 should either pin launch dependencies or document exact server install versions.

## Launch Blockers

1. Any failed server `secret_scan.py`.
2. Any failed server `run_all_debug_checks.py`.
3. More than one Telegram poller for the same token.
4. Missing or unsafe `.env`.
5. DonnaGraph enabled without rollback plan.
6. Live beta reminder confirm/cancel failures.
7. Any user-facing secret, stack trace, internal state, or raw callback payload leak.
