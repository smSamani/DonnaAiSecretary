# TASK 029 — Reminder Action Graph Real

## Objective

Implement the real ReminderAction LangGraph workflow.

## Depends On

- TASK 025 complete.
- TASK 026 complete.
- Sprint 06 ReminderAction tool complete.

## Allowed Files

```text
app/graphs/reminder_action_graph.py
app/tools/reminder_actions.py
app/graphs/interrupts.py
tests/graphs/test_reminder_action_graph.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram callbacks;
- put button formatting in graph core;
- add V1 fallback.

## Required Nodes

```text
parse_action_intent
resolve_target_reminder
ask_user_if_ambiguous
confirm_if_destructive
execute_reminder_action_tool
record_before_after
build_action_result
```

## Target Resolution Priority

```text
1. callback reminder id
2. reply context reminder id
3. active reminder only if unambiguous
4. ask user
```

## Destructive Action Confirmation

For cancel/delete/merge-like actions:

- require confirmation-ready interrupt;
- do not execute immediately if confirmation is required.

## Acceptance Criteria

- Mark Done works;
- Cancel Reminder asks confirmation or uses confirmed state;
- ambiguous reminder target interrupts;
- repeated action is idempotent;
- before/after snapshot recorded;
- no Telegram dependency.

## Required Checks

```bash
python -m compileall app
pytest tests/graphs/test_reminder_action_graph.py
```

## Handoff Update Required

Set next task to:

```text
TASK_030_READ_MEMORY_GRAPH_REAL.md
```
