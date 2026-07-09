# TASK 019 — ReadApplicationMemory Tool

## Objective

Implement the real read-only application memory tool.

The tool answers questions about saved jobs, applications, contacts, events, reminders, and semantic chunks.

## Depends On

- Sprint 05 complete.
- Repositories available.
- Memory/context resolver available.

## Allowed Files

```text
app/tools/read_application_memory.py
app/tools/search_context.py
app/memory/semantic_memory.py
app/memory/context_resolver.py
tests/tools/test_read_application_memory.py
```

## Forbidden Files / Actions

Do not:

- write to DB;
- create reminders;
- save notes;
- implement Telegram handlers;
- format final Telegram-specific cards;
- add V1 fallback.

## Inputs

The tool should accept a typed input containing:

```text
user_id
chat_id
question
target_company_hint
target_role_hint
resolved_context
include_semantic
limit
```

## Retrieval Sources

Read from:

```text
jobs
job_events
contacts
reminders
job_chunks
conversation_timeline
```

## Behavior

- Resolve target job/company if provided.
- If no target is clear, return a structured clarification requirement.
- Retrieve structured facts first.
- Retrieve semantic chunks second if available.
- Return structured tool result for presentation layer.
- No writes.

## Required Output

Return a typed result with:

```text
success
target_job_id
company_name
role_title
facts
contacts
open_reminders
recent_events
semantic_context
warnings
```

## Acceptance Criteria

- company lookup works;
- role lookup works;
- open reminder lookup works;
- semantic fallback is optional but interface-ready;
- no writes occur;
- ambiguous target produces clarification-ready result;
- tests pass.

## Required Checks

```bash
python -m compileall app
pytest tests/tools/test_read_application_memory.py
```

## Handoff Update Required

Set next task to:

```text
TASK_020_SAVE_APPLICATION_NOTE_TOOL.md
```
