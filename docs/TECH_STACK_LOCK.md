# Tech Stack Lock

This file defines the recommended V3 beta stack.

It is a lock of direction, not a blind fixed-version list.

## Runtime

- Python 3.13.x if all selected libraries support it.
- If compatibility issues appear, use the latest stable Python version supported by all selected libraries.
- `uv` for dependency and environment management.
- `pyproject.toml` as the package/dependency source.

## Telegram

- `aiogram` 3.x.
- Polling mode for V3 beta.
- Webhook can be added later if needed.
- Never run polling and webhook at the same time.
- Use `delete_webhook(drop_pending_updates=True)` before polling where appropriate.

## Web / Health

- FastAPI can be used for `/health` and operational endpoints if needed.
- Do not mix health endpoints with Telegram business logic.

## AI Framework

- LangChain latest stable at implementation time.
- LangGraph latest stable at implementation time.
- LangGraph checkpoint persistence for workflow state.
- LangSmith optional only; must not be required for local/beta runtime.
- Pydantic 2.x for typed schemas and structured outputs.

## Model Layer

- Provider-agnostic `app/ai/model_client.py`.
- Supported provider direction:
  - Google Gemini;
  - OpenAI;
  - Anthropic;
  - OpenRouter;
  - ZAI / GLM;
  - other providers later through adapters.
- Routing/extraction/final answer model names must come from config/env.
- No provider-specific logic inside business tools.

## Database

- PostgreSQL.
- pgvector for semantic memory.
- SQLAlchemy 2.x async ORM.
- Alembic for migrations.
- Repositories for business data access.
- LangGraph checkpoints are separate from business truth.

## Testing

- pytest.
- pytest-asyncio.
- compileall.
- DB smoke tests.
- graph smoke tests.
- custom debug scripts.

## Formatting

- ruff.
- ruff format or black.
- Keep formatting tools consistent once chosen.

## Type Checking

- pyright or mypy.
- Prefer typed interfaces for agent/tool/memory contracts.

## Version Rule

Do not blindly copy old V2 dependency versions.

Before pinning exact versions:

1. Check official docs when unsure.
2. Install candidate versions.
3. Run dependency smoke tests.
4. Run compile and unit tests.
5. Pin exact versions only after smoke tests pass.

## External Research Rule

If an API or library behavior is uncertain, check official documentation before coding.

Preferred official docs:

- LangChain;
- LangGraph;
- aiogram;
- FastAPI;
- SQLAlchemy;
- Alembic;
- Pydantic;
- uv;
- pytest;
- pgvector;
- PostgreSQL.

If internet access is unavailable, write `Decision Required` in the sprint handoff instead of guessing.
