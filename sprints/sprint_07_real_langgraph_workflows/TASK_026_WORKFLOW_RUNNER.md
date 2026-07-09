# TASK 026 — Workflow Runner

## Objective

Implement a workflow runner that can start and resume LangGraph workflows safely.

## Depends On

- TASK 025 complete.
- LangGraph dependency chosen/available.

## Allowed Files

```text
app/graphs/workflow_runner.py
app/graphs/checkpointing.py
app/graphs/interrupts.py
tests/graphs/test_workflow_runner.py
```

## Forbidden Files / Actions

Do not:

- implement specific business graphs in this task;
- add Telegram logic;
- put business DB truth into checkpoints;
- add V1 fallback.

## Requirements

Implement:

- workflow start;
- workflow resume;
- thread_id support;
- checkpoint configuration;
- mapping graph output to:
  - completed;
  - needs_user_input;
  - failed;
- sanitized error handling.

## Checkpoint Rules

- Checkpoints store workflow state only.
- Business records stay in PostgreSQL business tables.
- Do not store DB sessions, secrets, or Telegram objects in checkpoints.

## Interrupt Rules

Create typed interrupt payloads for:

```text
missing_reminder_time
reminder_confirmation
missing_company_or_job
company_context_mismatch
destructive_action_confirmation
ambiguous_reminder_target
save_note_confirmation
```

## Acceptance Criteria

- runner can start a minimal test graph;
- runner can resume a minimal interrupted graph if supported by selected LangGraph version;
- checkpoint config is isolated;
- errors are sanitized;
- no business logic is added.

## Required Checks

```bash
python -m compileall app
pytest tests/graphs/test_workflow_runner.py
```

If LangGraph API is uncertain, check official docs first and record sources in `HANDOFF.md`.

## Handoff Update Required

Set next task to:

```text
TASK_027_SAVE_NOTE_GRAPH_REAL.md
```
