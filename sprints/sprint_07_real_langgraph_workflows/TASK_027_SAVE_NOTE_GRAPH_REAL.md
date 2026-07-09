# TASK 027 — Save Note Graph Real

## Objective

Implement the real SaveApplicationNote LangGraph workflow.

## Depends On

- TASK 025 complete.
- TASK 026 complete.
- Sprint 06 SaveApplicationNote tool complete.

## Allowed Files

```text
app/graphs/save_note_graph.py
app/tools/save_application_note.py
app/memory/context_resolver.py
tests/graphs/test_save_note_graph.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram handlers;
- directly write to DB inside graph nodes except through tools/repositories;
- add V1 fallback;
- expose graph internals to user-facing output.

## Required Nodes

Graph must include logical nodes for:

```text
load_memory
extract_fields
resolve_target
detect_company_mismatch
ask_clarification_if_needed
execute_save_tool
record_timeline_or_action
build_note_result
```

## Critical Rule

```text
Explicit company in current message beats active context.
```

## Interrupt Cases

Support clarification when:

- company/role target is ambiguous;
- extracted company conflicts with active context and confidence is low;
- user intent indicates correction but previous payload is missing.

## Acceptance Criteria

- clear save flow works;
- ambiguous target returns `needs_user_input`;
- wrong-company save prevention test passes;
- graph state remains serializable;
- no Telegram dependency.

## Required Tests

```text
active context = Steel Door
input company = Driving Test Success Limited
expected save target = Driving Test Success Limited
```

```text
input company missing
active context = Steel Door
expected target = Steel Door only if unambiguous
```

```text
ambiguous target
expected = interrupt/clarification
```

## Required Checks

```bash
python -m compileall app
pytest tests/graphs/test_save_note_graph.py
```

## Handoff Update Required

Set next task to:

```text
TASK_028_REMINDER_GRAPH_REAL.md
```
