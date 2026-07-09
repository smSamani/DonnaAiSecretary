# TASK 061 — Production Runbook

## Objective

Create production operation notes for V3 beta.

## Depends On

- Local runbook complete.
- Runtime configuration reviewed.

## Allowed Files

```text
docs/PRODUCTION_RUNBOOK.md
docs/SECURITY.md
```

## Forbidden Files / Actions

Do not:

- include real server IP;
- include SSH key path;
- include tokens;
- include DB passwords;
- suggest V1 fallback rollback.

## Required Sections

```text
Deployment overview
Environment variables
One poller rule
Secret handling
Database migration process
Starting/stopping service
Logging
Health checks
Restart strategy
Backup reminder
Rollback plan without V1 fallback
Common failures
```

## Rollback Rule

Rollback can revert to a previous V3 beta build or disable bot safely.

Do not reintroduce V1 fallback.

## Acceptance Criteria

- production runbook exists;
- no secrets;
- one poller rule documented;
- rollback avoids V1 fallback;
- health checks referenced.

## Handoff Update Required

Set next task to:

```text
TASK_062_BACKUP_AND_RECOVERY_NOTES.md
```
