# TASK 028 — Reminder Graph Real

## Objective

Implement the real CreateReminder LangGraph workflow with missing-time interrupt and confirmation.

## Depends On

- TASK 025 complete.
- TASK 026 complete.
- Sprint 06 CreateReminder tool complete.

## Allowed Files

```text
app/graphs/reminder_graph.py
app/tools/create_reminder.py
app/graphs/interrupts.py
tests/graphs/test_reminder_graph_real.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram handlers;
- format Telegram-specific messages inside graph core;
- add V1 fallback;
- create reminders without idempotency.

## Required Nodes

```text
load_memory
extract_task_and_time
resolve_company_or_job
missing_time_interrupt
confirmation_interrupt
execute_create_reminder_tool
record_timeline_or_action
build_reminder_result
```

## Required Flow

### Explicit Time

```text
User: Remind me to call Steel Door tomorrow at 10
→ resolve context
→ confirmation
→ create reminder
→ result
```

### Missing Time

```text
User: Remind me to call Steel Door
→ missing_reminder_time interrupt
User: tomorrow at 10
→ validate time
→ confirmation
→ create reminder
→ result
```

## Acceptance Criteria

- explicit-time reminder works;
- missing-time interrupt works;
- resume with time works;
- confirmation path works;
- duplicate confirmation is idempotent;
- graph state serializable;
- no Telegram objects.

## Required Checks

```bash
python -m compileall app
pytest tests/graphs/test_reminder_graph_real.py
```

## Handoff Update Required

Set next task to:

```text
TASK_029_REMINDER_ACTION_GRAPH_REAL.md
```
