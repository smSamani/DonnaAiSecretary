# TASK 057 — Beta Acceptance Review

## Objective

Run and document the final V3 beta acceptance review.

## Depends On

- TASK 052 to TASK 056 complete.
- Sprint 10 checks complete.

## Allowed Files

```text
docs/BETA_ACCEPTANCE_REPORT.md
docs/BETA_ACCEPTANCE_CRITERIA.md
scripts/run_all_debug_checks.py
sprints/sprint_11_beta_integration/STATUS.md
sprints/sprint_11_beta_integration/HANDOFF.md
```

## Forbidden Files / Actions

Do not:

- implement new features;
- hide failing tests;
- add V1 fallback;
- claim beta is ready if required checks fail.

## Required Review Checklist

Confirm:

```text
No V1
transport-only handlers
Agent owns routing
Memory manager tested
explicit company rule tested
save note works
read memory works
reminder interrupt works
buttons work
reply context works
idempotency works
DB persistence works
clean English output
secret scan passes
debug checks pass
```

## Required Report

Create:

```text
docs/BETA_ACCEPTANCE_REPORT.md
```

Include:

- date;
- commit/status summary;
- checks run;
- passed items;
- failed items;
- known limitations;
- go/no-go recommendation;
- next steps.

## Acceptance Criteria

- report exists;
- all criteria checked;
- failing criteria are documented honestly;
- run_all_debug_checks executed;
- beta readiness status is clear.

## Required Checks

```bash
python scripts/run_all_debug_checks.py
```

## Handoff Update Required

Mark Sprint 11 complete if beta acceptance passes or document blockers.

Set next sprint to:

```text
sprints/sprint_12_release_and_deployment
```

Set next task to:

```text
sprints/sprint_12_release_and_deployment/TASK_058_RUNTIME_CONFIGURATION_REVIEW.md
```
