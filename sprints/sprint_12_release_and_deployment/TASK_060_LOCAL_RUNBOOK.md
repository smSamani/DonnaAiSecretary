# TASK 060 — Local Runbook

## Objective

Create local development/run instructions.

## Depends On

- Runtime config known.
- DB/migration process known.
- Test/debug scripts known.

## Allowed Files

```text
docs/LOCAL_RUNBOOK.md
README.md
```

## Forbidden Files / Actions

Do not:

- include real secrets;
- include private server values;
- add V1 fallback instructions.

## Required Sections

```text
Prerequisites
Clone/setup
Install dependencies with uv
Create .env from .env.example
PostgreSQL setup
pgvector setup
Run migrations
Run tests
Run debug checks
Start Telegram bot in polling mode
Common issues
How to switch models using sprint files
```

## Acceptance Criteria

- runbook is step-by-step;
- no secrets;
- commands are copy-paste friendly;
- includes troubleshooting;
- README links to runbook.

## Required Checks

No code check required unless README formatting check exists.

## Handoff Update Required

Set next task to:

```text
TASK_061_PRODUCTION_RUNBOOK.md
```
