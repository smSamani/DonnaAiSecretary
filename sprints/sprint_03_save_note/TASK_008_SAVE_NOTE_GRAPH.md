# TASK 008 — Save Note Graph

## Objective

Implement save-note LangGraph workflow skeleton.

## Allowed Files

```text
app/graphs/save_note_graph.py
app/graphs/base.py
app/tools/save_application_note.py
app/memory/context_resolver.py
tests/graphs/
```

## Requirements

Graph nodes:

1. extract structured fields;
2. resolve target company/role;
3. check explicit company vs active context;
4. ask clarification if ambiguous;
5. execute safe save through repository interface;
6. record action history;
7. build note card.

Repository can be interface/stub if DB sprint not complete.

## Acceptance Criteria

- graph state is serializable;
- no Telegram objects in graph state;
- explicit company wins;
- tests cover target resolution.
