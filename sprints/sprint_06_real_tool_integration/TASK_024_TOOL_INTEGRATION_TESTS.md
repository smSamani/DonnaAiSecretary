# TASK 024 — Tool Integration Tests

## Objective

Add integration tests proving the real tools work together through repositories and action history.

## Depends On

- TASK 019 complete.
- TASK 020 complete.
- TASK 021 complete.
- TASK 022 complete.
- TASK 023 complete.

## Allowed Files

```text
tests/integration/test_tools_flow.py
tests/tools/
scripts/run_all_debug_checks.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram integration;
- implement LangGraph workflows;
- add V1 fallback;
- rely on production DB.

## Required Test Flows

### Save Note → Read Memory

```text
Save application note for Driving Test Success Limited.
Read memory for Driving Test Success Limited.
Expected: saved facts are retrievable.
```

### Save Note → Create Reminder

```text
Save Steel Door job.
Create reminder linked to Steel Door.
Expected: reminder has job_id.
```

### Create Reminder → Mark Done

```text
Create reminder.
Mark done.
Expected: status done and completed_at set.
```

### List Inventory

```text
Create open jobs and reminders.
List open applications.
List pending reminders.
Expected: records returned.
```

### Wrong Company Prevention

```text
Active context = Steel Door.
Input company = Driving Test Success Limited.
Expected: saved under Driving Test Success Limited.
```

### Duplicate Write Prevention

```text
Repeat same save/reminder action.
Expected: one business record or duplicate-safe result.
```

## Acceptance Criteria

- integration tests pass;
- no Telegram dependency;
- no graph dependency unless already safe;
- test DB usage documented;
- run_all_debug_checks includes tool integration if safe.

## Required Checks

```bash
python -m compileall app tests
pytest tests/integration/test_tools_flow.py
python scripts/run_all_debug_checks.py
```

## Handoff Update Required

Mark Sprint 06 complete.

Set next sprint to:

```text
sprints/sprint_07_real_langgraph_workflows
```

Set next task to:

```text
sprints/sprint_07_real_langgraph_workflows/TASK_025_BASE_GRAPH_STATE.md
```
