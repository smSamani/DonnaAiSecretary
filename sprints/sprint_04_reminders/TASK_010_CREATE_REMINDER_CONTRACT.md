# TASK 010 — Create Reminder Contract

## Objective

Define reminder creation contract.

## Allowed Files

```text
app/tools/create_reminder.py
app/graphs/reminder_graph.py
app/utils/dates.py
tests/tools/
```

## Requirements

Extract:

- task;
- company/job context;
- reminder time;
- contact;
- source message/reply context.

If time is missing, return interrupt request.

## Acceptance Criteria

- explicit time parsed into timezone-aware datetime;
- missing time triggers `missing_reminder_time`;
- no duplicate writes.
