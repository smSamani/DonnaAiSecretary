# Decisions Log

Use this file for decisions that must survive model switches.

## ADR-001 — Use LangGraph As Workflow Engine

Reason:

- durable workflows;
- interrupts/resume;
- stateful workflows;
- checkpoints;
- safer human verification;
- better testability than visual flow spaghetti.

## ADR-002 — Use PostgreSQL As Business Source Of Truth

Reason:

- structured jobs/reminders/events;
- reliable transactions;
- queryable state;
- good fit with pgvector.

## ADR-003 — Use pgvector For Semantic Memory

Reason:

- semantic search over notes and requirements;
- memory stays close to business DB;
- links chunks to jobs/events/raw inputs.

## ADR-004 — No V1 In Runtime Architecture

Reason:

- old fallback causes confusing behavior;
- silent fallback can save to wrong targets;
- V3 needs one clean normal path.

## ADR-005 — Controlled Agent, Not Unbounded ReAct

Reason:

- DB writes must be safe;
- user data is sensitive;
- workflow is product-specific;
- tools should be explicit and testable.

## ADR-006 — Model-Independent Task System

Reason:

- coding tools have token limits;
- different models may continue work;
- Markdown task files and git diff are more reliable than chat memory.

## Pending Decisions

Add unresolved decisions here in this format:

```markdown
### DECISION-PENDING-001 — Title

Question:
...

Options:
A. ...
B. ...

Recommendation:
...

Status:
Pending
```
