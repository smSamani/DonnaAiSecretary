# TASK 054 — End-To-End Reminder Create

## Objective

Prove reminder creation works end-to-end with explicit time and missing-time interrupt/resume.

## Depends On

- CreateReminder tool real complete.
- Reminder graph real complete.
- Reminder cards complete.

## Allowed Files

```text
tests/e2e/test_reminder_create_e2e.py
scripts/debug_e2e_reminder_create.py
scripts/run_all_debug_checks.py
```

Optional if fixing integration bugs:

```text
app/agent/
app/graphs/reminder_graph.py
app/tools/create_reminder.py
app/presentation/reminder_cards.py
```

## Forbidden Files / Actions

Do not:

- call real Telegram API in tests;
- add new reminder features beyond beta;
- add V1 fallback.

## Scenario 1 — Explicit Time

Input:

```text
Remind me to call Steel Door tomorrow at 10
```

Expected:

```text
resolve Steel Door
confirmation
create reminder
return reminder card
```

## Scenario 2 — Missing Time

Input:

```text
Remind me to call Steel Door
```

Expected:

```text
missing_reminder_time interrupt
user replies "tomorrow at 10"
confirmation
create reminder
return reminder card
```

## Acceptance Criteria

- explicit time path works;
- missing time path works;
- resume works;
- reminder stored UTC;
- display time uses Europe/London;
- duplicate confirmation does not duplicate reminder;
- action history recorded.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/e2e/test_reminder_create_e2e.py
python scripts/debug_e2e_reminder_create.py
```

## Handoff Update Required

Set next task to:

```text
TASK_055_END_TO_END_MARK_DONE.md
```
