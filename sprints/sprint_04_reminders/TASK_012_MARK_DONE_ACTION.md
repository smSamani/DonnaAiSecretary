# TASK 012 — Mark Reminder Done

## Objective

Implement reminder `Mark Done` action.

## Requirements

Target reminder can come from:

- callback data;
- Telegram reply context;
- recent active reminder only if unambiguous.

## Acceptance Criteria

- mark done updates reminder once;
- repeated callback is idempotent;
- action history records before/after;
- clean action card returned.
