# TASK 041 — Reminder Cards

## Objective

Implement clean reminder cards with safe action buttons.

## Depends On

- TASK 039 complete.

## Allowed Files

```text
app/presentation/reminder_cards.py
app/presentation/buttons.py
tests/presentation/test_reminder_cards.py
```

## Forbidden Files / Actions

Do not:

- call Telegram API;
- write DB records;
- add business action logic;
- add V1 fallback.

## Required Card Example

```text
⏰ Reminder set

Company
Steel Door Company Limited

Task
Call Steel Door

Time
Tue, 7 Jul at 10:00

Contact
Jordan
01785 526016
```

## Required Buttons

```text
Mark Done
Edit Time
Cancel Reminder
View Context
```

## Supported Reminder Card Types

- reminder set;
- reminder confirmation;
- missing time prompt;
- reminder updated;
- reminder cancelled.

## Acceptance Criteria

- time displays in configured timezone;
- buttons use safe callback payloads;
- no raw user text in callback data;
- no internals;
- tests pass.

## Required Checks

```bash
python -m compileall app
pytest tests/presentation/test_reminder_cards.py
```

## Handoff Update Required

Set next task to:

```text
TASK_042_ACTION_CARDS.md
```
