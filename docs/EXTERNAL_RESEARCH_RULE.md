# External Research Rule

This project is expected to be maintained across multiple models and coding tools.

Models must not guess APIs when official docs are needed.

## When Research Is Required

Use internet search or official documentation before coding if:

- the model is unsure how to implement something;
- a library/API/version may have changed;
- a dependency version must be selected or pinned;
- current best practice matters;
- LangChain, LangGraph, aiogram, FastAPI, SQLAlchemy, Alembic, Pydantic, uv, pytest, pgvector, or PostgreSQL usage is uncertain.

## Preferred Sources

Prefer official docs:

- LangChain docs;
- LangGraph docs;
- aiogram docs;
- FastAPI docs;
- SQLAlchemy docs;
- Alembic docs;
- Pydantic docs;
- uv docs;
- pytest docs;
- pgvector docs;
- PostgreSQL docs.

## Rules

- Do not guess APIs.
- Do not rely on outdated memory.
- Do not copy old V2 dependency versions blindly.
- If research affects implementation, mention researched sources in `HANDOFF.md`.
- If internet access is unavailable, write a `Decision Required` section instead of guessing.

## Handoff Format For Research

Add this to `HANDOFF.md` when research was used:

```markdown
## External Research Used

- Topic:
- Source:
- Finding:
- Impact on implementation:
```
