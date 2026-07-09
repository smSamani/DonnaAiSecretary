# TASK 005 — Tool Registry Skeleton

## Objective

Implement the controlled tool registry.

## Allowed Files

```text
app/agent/tool_registry.py
app/agent/tool_definition.py
app/tools/
tests/agent/
```

## Requirements

- Register known tools by name.
- Retrieve tool by name.
- List tools by supported intent.
- Refuse unknown tool names.
- No dynamic tool invention.

Tool names:

```text
ReadApplicationMemory
SearchContext
SaveApplicationNote
CreateReminder
ReminderAction
ViewContext
ListOpenApplications
ListReminders
```

## Acceptance Criteria

- tests pass;
- unknown tool lookup fails safely;
- no actual business implementation yet.
