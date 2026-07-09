# TASK 030 — Read Memory Graph Real

## Objective

Implement the real ReadApplicationMemory LangGraph workflow.

This workflow is read-only.

## Depends On

- TASK 025 complete.
- TASK 026 complete.
- Sprint 06 ReadApplicationMemory tool complete.

## Allowed Files

```text
app/graphs/read_memory_graph.py
app/tools/read_application_memory.py
tests/graphs/test_read_memory_graph.py
```

## Forbidden Files / Actions

Do not:

- write to DB;
- create reminders;
- save notes;
- implement Telegram handlers;
- add V1 fallback.

## Required Nodes

```text
normalize_question
resolve_company_or_job
retrieve_structured_context
retrieve_semantic_context
compose_answer_payload
build_answer_result
```

## Behavior

- If target is clear, answer from DB + semantic memory.
- If target is ambiguous, return clarification-ready result.
- If no memory exists, respond cleanly that no saved information exists.
- Do not hallucinate facts.

## Acceptance Criteria

- read-only behavior;
- clear company retrieval works;
- ambiguous company interrupts/clarifies;
- semantic chunks included if available;
- no writes;
- no Telegram dependency.

## Required Checks

```bash
python -m compileall app
pytest tests/graphs/test_read_memory_graph.py
```

## Handoff Update Required

Set next task to:

```text
TASK_031_INTERRUPT_RESUME_TESTS.md
```
