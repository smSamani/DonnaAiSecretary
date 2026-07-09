# TASK 023 — List Inventory Tools

## Objective

Implement tools for listing open applications and pending reminders.

## Depends On

- Sprint 05 complete.
- Repository layer exists.

## Allowed Files

```text
app/tools/list_inventory.py
tests/tools/test_list_inventory.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram handlers;
- implement presentation formatting beyond structured output;
- add new product scope;
- add V1 fallback.

## Tools

Implement:

```text
ListOpenApplications
ListReminders
```

## ListOpenApplications Requirements

Support:

```text
user_id
status filter
company filter
limit
include_next_action
include_contact
```

Return:

```text
jobs
company
role
status
location
next_action
next_action_at
contact
recent_event_summary
```

## ListReminders Requirements

Support:

```text
user_id
status filter
date range
company filter
limit
```

Return:

```text
reminders
company
task
time
status
contact
source_summary
```

## Acceptance Criteria

- open applications list works;
- pending reminders list works;
- filters work where implemented;
- output is structured;
- no writes;
- tests pass.

## Required Checks

```bash
python -m compileall app
pytest tests/tools/test_list_inventory.py
```

## Handoff Update Required

Set next task to:

```text
TASK_024_TOOL_INTEGRATION_TESTS.md
```
