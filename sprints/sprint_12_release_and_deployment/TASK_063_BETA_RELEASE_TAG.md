# TASK 063 — Beta Release Tag

## Objective

Prepare the repository for V3 Beta release/tag.

## Depends On

- Sprint 11 beta acceptance complete.
- Sprint 12 docs complete.

## Allowed Files

```text
README.md
CHANGELOG.md
docs/BETA_ACCEPTANCE_REPORT.md
docs/RELEASE_CHECKLIST.md
sprints/sprint_12_release_and_deployment/STATUS.md
sprints/sprint_12_release_and_deployment/HANDOFF.md
```

## Forbidden Files / Actions

Do not:

- tag release if checks fail;
- hide known limitations;
- add V1 fallback;
- include secrets.

## Required Release Checklist

Create:

```text
docs/RELEASE_CHECKLIST.md
```

Must include:

```text
all debug checks pass
all beta acceptance criteria pass
README updated
CHANGELOG created
.env.example complete
secret scan passes
local runbook exists
production runbook exists
backup docs exist
known limitations documented
tag instruction written
```

## CHANGELOG

Create or update:

```text
CHANGELOG.md
```

Include:

```text
V3 Beta
- clean Agent-first architecture
- PostgreSQL memory
- LangGraph workflows
- Telegram UX
- save/read/reminder/mark done flows
- known limitations
```

## Tag Instruction

Document recommended tag command but do not run unless user explicitly asks:

```bash
git tag v3.0.0-beta.1
git push origin v3.0.0-beta.1
```

## Acceptance Criteria

- release checklist exists;
- changelog exists;
- README reflects beta state;
- no secrets;
- final handoff states beta status honestly.

## Required Checks

```bash
python scripts/run_all_debug_checks.py
python scripts/secret_scan.py
```

## Handoff Update Required

Mark Sprint 12 complete.

Final status should state one of:

```text
V3 Beta ready
V3 Beta blocked
V3 Beta partially ready with limitations
```
