# TASK 021 — CreateReminder Tool Real

## Objective

Connect reminder creation to real DB repositories, context resolution, and action history.

## Depends On

- Sprint 05 complete.
- Reminder contract/skeleton exists from Sprint 04.
- Idempotency service exists.

## Allowed Files

```text
app/tools/create_reminder.py
app/utils/dates.py
app/memory/context_resolver.py
tests/tools/test_create_reminder_real.py
```

Optional if needed:

```text
app/db/repositories.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram handler logic;
- implement LangGraph workflow orchestration;
- add V1 fallback;
- create reminders without idempotency.

## Required Behavior

- Parse explicit reminder time.
- Return missing-time interrupt-ready result when time is missing.
- Resolve job/company context.
- Link reminder to job when resolved.
- Store reminder time in UTC.
- Display-ready data should use configured timezone, default Europe/London.
- Store source message/reply context.
- Record action history.
- Prevent duplicate reminders for repeated same confirmation.

## Required Inputs

```text
user_id
chat_id
message_id
task
time_text
target_company_hint
target_job_id
reply_context
source_summary
timezone
idempotency_key
```

## Required Output

```text
success
needs_user_input
interrupt_type
reminder_id
job_id
task
reminder_at_utc
display_time
warnings
```

## Acceptance Criteria

- explicit time creates DB reminder;
- missing time produces `missing_reminder_time`;
- job-linked reminder works;
- unlinked reminder works if allowed;
- idempotency prevents duplicate reminder writes;
- no Telegram dependency.

## Required Checks

```bash
python -m compileall app
pytest tests/tools/test_create_reminder_real.py
```

## Handoff Update Required

Set next task to:

```text
TASK_022_REMINDER_ACTION_TOOL_REAL.md
```
