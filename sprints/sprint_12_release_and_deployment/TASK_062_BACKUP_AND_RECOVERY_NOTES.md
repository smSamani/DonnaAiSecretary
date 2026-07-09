# TASK 062 — Backup And Recovery Notes

## Objective

Document backup and recovery approach for business memory and workflow state.

## Depends On

- DB schema complete.
- Checkpoint strategy known.

## Allowed Files

```text
docs/BACKUP_AND_RECOVERY.md
```

## Forbidden Files / Actions

Do not:

- include real credentials;
- include private server paths;
- add V1 fallback;
- expose sensitive user content.

## Required Sections

```text
What to back up
PostgreSQL backup
PostgreSQL restore
pgvector / semantic memory notes
Action history audit
Conversation timeline recovery
LangGraph checkpoint cleanup
Semantic memory regeneration
Disaster recovery checklist
```

## Important Distinction

Document clearly:

```text
Business truth = PostgreSQL business tables.
Workflow state = LangGraph checkpoints.
```

If checkpoints are lost, in-progress workflows may be lost, but saved jobs/reminders/events should remain in business tables.

## Acceptance Criteria

- backup/recovery doc exists;
- distinction between business truth and checkpoints is clear;
- no secrets;
- recovery steps are practical.

## Handoff Update Required

Set next task to:

```text
TASK_063_BETA_RELEASE_TAG.md
```
