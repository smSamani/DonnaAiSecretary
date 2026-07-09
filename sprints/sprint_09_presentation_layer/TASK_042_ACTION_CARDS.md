# TASK 042 — Action Cards

## Objective

Implement action result cards for completed reminder actions and safe state changes.

## Depends On

- TASK 039 complete.

## Allowed Files

```text
app/presentation/action_cards.py
tests/presentation/test_action_cards.py
```

## Forbidden Files / Actions

Do not:

- call Telegram API;
- write DB records;
- add action execution logic;
- add V1 fallback.

## Required Card Examples

### Reminder completed

```text
✅ Reminder completed

Task
Call Steel Door

Status
Pending → Done
```

### Reminder cancelled

```text
🚫 Reminder cancelled

Task
Call Steel Door

Status
Pending → Cancelled
```

### Reminder time updated

```text
✏️ Reminder updated

Task
Call Steel Door

Time
Old time → New time
```

## Acceptance Criteria

- before/after state can be displayed;
- no raw snapshots exposed;
- no internals;
- English output;
- tests pass.

## Required Checks

```bash
python -m compileall app
pytest tests/presentation/test_action_cards.py
```

## Handoff Update Required

Set next task to:

```text
TASK_043_ANSWER_CARDS.md
```
