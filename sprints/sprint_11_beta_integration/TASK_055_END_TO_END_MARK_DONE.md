# TASK 055 — End-To-End Mark Done

## Objective

Prove reminder Mark Done works end-to-end through Agent, graph/tool, DB, action history, and presentation.

## Depends On

- TASK 054 complete.
- Reminder action tool/graph/card complete.

## Allowed Files

```text
tests/e2e/test_mark_done_e2e.py
scripts/debug_e2e_mark_done.py
scripts/run_all_debug_checks.py
```

Optional if fixing integration bugs:

```text
app/agent/
app/graphs/reminder_action_graph.py
app/tools/reminder_actions.py
app/presentation/action_cards.py
```

## Forbidden Files / Actions

Do not:

- call real Telegram API in tests;
- add unrelated reminder actions;
- add V1 fallback.

## Scenario

Setup:

```text
Existing pending reminder for Steel Door.
```

Input:

```text
callback: agent:rem:done:<reminder_id>
```

Expected:

```text
AgentRequest callback
→ ReminderAction Graph
→ ReminderAction Tool
→ DB reminder status Done
→ action history before/after
→ Action Card
```

## Acceptance Criteria

- reminder becomes done;
- completed_at set;
- repeated callback is idempotent;
- action history recorded;
- action card returned;
- callback target wins over active context.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/e2e/test_mark_done_e2e.py
python scripts/debug_e2e_mark_done.py
```

## Handoff Update Required

Set next task to:

```text
TASK_056_REPLY_CONTEXT_E2E.md
```
