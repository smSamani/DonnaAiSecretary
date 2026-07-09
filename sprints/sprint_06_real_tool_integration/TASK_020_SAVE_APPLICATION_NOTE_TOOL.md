# TASK 020 — SaveApplicationNote Tool

## Objective

Implement the real safe save-note tool connected to DB repositories, raw input storage, event storage, semantic chunks, and action history.

## Depends On

- Sprint 05 complete.
- Context resolver exists.
- ApplicationExtraction contract exists or will be completed in this task.

## Allowed Files

```text
app/tools/save_application_note.py
app/ai/extraction.py
app/memory/context_resolver.py
app/memory/action_history.py
tests/tools/test_save_application_note.py
```

Optional if needed:

```text
app/db/repositories.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram handlers;
- implement graph workflow orchestration;
- create uncontrolled LLM loops;
- add V1 fallback;
- silently save to ambiguous target.

## Required Behavior

1. Accept typed save-note input.
2. Extract structured application fields.
3. Resolve target company/role.
4. Enforce explicit-company-over-active-context rule.
5. Create or update `jobs`.
6. Create `raw_inputs`.
7. Create `job_events`.
8. Create `job_chunks` if semantic memory is enabled/available.
9. Record action history.
10. Return structured result for presentation layer.

## Critical Rule

```text
If the current message includes a clear company name, save under that company.
Active context is only fallback when the current message does not clearly name a company.
```

## Ambiguity Behavior

If target is ambiguous:

- do not write;
- return `needs_user_input`;
- include clarification options where possible.

## Required Tests

- new explicit company creates/uses new company;
- active context does not override explicit company;
- missing company with clear active context can use active context;
- ambiguous target asks clarification;
- duplicate save input is idempotent;
- raw input and job event are created;
- action history is recorded.

## Acceptance Criteria

- save tool writes through repositories only;
- idempotency works;
- action history works;
- no Telegram dependency;
- no V1 reference.

## Required Checks

```bash
python -m compileall app
pytest tests/tools/test_save_application_note.py
```

## Handoff Update Required

Set next task to:

```text
TASK_021_CREATE_REMINDER_TOOL_REAL.md
```
