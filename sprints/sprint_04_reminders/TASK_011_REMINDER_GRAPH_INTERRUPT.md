# TASK 011 — Reminder Graph Interrupt

## Objective

Implement LangGraph interrupt/resume for missing reminder time.

## Requirements

Flow:

```text
User: Remind me to call Steel Door
Bot: What time should I remind you?
User: Tomorrow at 10
Bot: confirmation
User: Confirm
Bot: reminder set
```

## Acceptance Criteria

- graph checkpoint/thread id is used;
- resume value is validated;
- final write is idempotent;
- tests cover interrupt and resume.
