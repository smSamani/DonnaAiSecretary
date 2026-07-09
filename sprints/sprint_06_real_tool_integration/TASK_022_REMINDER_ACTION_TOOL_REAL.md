# TASK 022 — ReminderAction Tool Real

## Objective

Implement real reminder actions connected to repositories and action history.

## Depends On

- Sprint 05 complete.
- TASK 021 complete.

## Allowed Files

```text
app/tools/reminder_actions.py
app/tools/mark_reminder_done.py
app/memory/action_history.py
tests/tools/test_reminder_actions_real.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram callbacks;
- implement presentation cards;
- add V1 fallback;
- perform destructive changes without confirmation-ready behavior.

## Actions

Implement:

```text
Mark Done
Cancel Reminder
Edit Time basic
View Context basic
```

## Target Resolution Priority

```text
1. callback reminder id
2. Telegram reply context reminder id
3. active reminder only if unambiguous
4. ask user / return ambiguity
```

## Action Requirements

### Mark Done

- set status to done;
- set completed_at;
- record before/after snapshot;
- idempotent if already done.

### Cancel Reminder

- set status to cancelled;
- set cancelled_at;
- confirmation-ready if destructive;
- record before/after snapshot.

### Edit Time Basic

- accept new datetime;
- update reminder_at;
- record before/after snapshot.

### View Context Basic

- read reminder and linked job/event context;
- no write.

## Acceptance Criteria

- callback target wins;
- reply target second;
- active context only if unambiguous;
- repeated Mark Done is safe;
- action history records before/after;
- no Telegram dependency.

## Required Checks

```bash
python -m compileall app
pytest tests/tools/test_reminder_actions_real.py
```

## Handoff Update Required

Set next task to:

```text
TASK_023_LIST_INVENTORY_TOOLS.md
```
