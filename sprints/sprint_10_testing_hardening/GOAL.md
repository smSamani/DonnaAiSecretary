# Sprint 10 — Testing And Hardening

## Goal

Harden the project against the most dangerous bugs: wrong context, duplicate writes, secret leaks, unsafe errors, and dependency drift.

## Sprint Success Criteria

- All sprint tasks are complete.
- Required tests/checks pass.
- `STATUS.md` and `HANDOFF.md` are updated after every task.
- No V1 fallback is introduced.
- Architecture lock remains respected.
- Any durable decision is recorded in `DECISIONS.md`.

## Task List

- `TASK_046_CONTEXT_SWITCH_TEST_SUITE.md`
- `TASK_047_IDEMPOTENCY_TEST_SUITE.md`
- `TASK_048_SECRET_SCAN.md`
- `TASK_049_ERROR_HANDLING_AND_LOGGING.md`
- `TASK_050_DEPENDENCY_AND_VERSION_CHECK.md`
- `TASK_051_RUN_ALL_DEBUG_CHECKS.md`

## Rules

- Implement only the current task.
- Do not redesign architecture.
- Do not expand scope.
- Respect allowed/forbidden files in each task.
- Use official docs if API/version details are unclear.
- If blocked, write `Decision Required` instead of guessing.
