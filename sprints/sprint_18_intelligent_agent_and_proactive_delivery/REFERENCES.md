# Sprint 18 — Required Official References (READ BEFORE CODING)

The executing model (Codex or other) **must** open and read the relevant official docs below for the task it is doing, and record in the task/HANDOFF the URLs reviewed, the date, and the concrete API facts it will use. Do not write LangChain/LangGraph/aiogram/pgvector code from memory — these APIs change between versions. Pin behavior to the versions this repo actually installs (check with `pip show langchain langgraph langchain-google-genai aiogram sqlalchemy alembic pgvector`).

Current known versions on the server (verify, do not assume): Python 3.11.15, `langchain` 1.3.11, `langgraph` 1.2.8, `langgraph-checkpoint-postgres` 3.1.0, `langchain-google-genai` 4.2.7, `pydantic` 2.13.4, `sqlalchemy` 2.0.51, `alembic` 1.18.5, `aiogram` 3.29.1, `pgvector` 0.5.0.

## Tool-calling agent (TASK_005, 006, 008)

- LangChain agents overview: https://docs.langchain.com/oss/python/langchain/agents
- Build an agent / `create_agent`: https://docs.langchain.com/oss/python/langchain/agents
- Tools & tool-calling: https://docs.langchain.com/oss/python/langchain/tools
- Bind tools to a model / `.bind_tools`: https://python.langchain.com/docs/how_to/tool_calling/
- Structured output (`with_structured_output`): https://python.langchain.com/docs/how_to/structured_output/
- LangGraph overview: https://docs.langchain.com/oss/python/langgraph/overview
- LangGraph Graph API (State, Nodes, Edges, conditional edges): https://docs.langchain.com/oss/python/langgraph/graph-api
- LangGraph prebuilt ReAct/tool agent (for reference on the loop shape, then bound it): https://langchain-ai.github.io/langgraph/reference/agents/
- "Thinking in LangGraph": https://docs.langchain.com/oss/python/langgraph/thinking-in-langgraph

Key facts to confirm and use: how the installed `langgraph` version exposes a tool-calling loop (custom StateGraph with an `agent` node that calls `llm.bind_tools(tools)` and a `tools` node, plus a conditional edge on `tool_calls`); how to cap iterations (a counter in state + conditional edge); how to force a final response after the cap.

## Human-in-the-loop / interrupts (TASK_005, 008)

- LangGraph interrupts: https://docs.langchain.com/oss/python/langgraph/interrupts
- LangChain human-in-the-loop: https://docs.langchain.com/oss/python/langchain/human-in-the-loop

Key facts: `interrupt(payload)` requires a checkpointer + stable `configurable.thread_id`; resume with `Command(resume=value)`; interrupt payloads must be JSON-serializable; code before `interrupt` re-runs on resume so side effects must be idempotent.

## Persistence / checkpointing (TASK_005)

- LangGraph persistence: https://docs.langchain.com/oss/python/langgraph/persistence
- Postgres checkpointer: https://langchain-ai.github.io/langgraph/reference/checkpoints/ (and this repo's `app/graphs/checkpointing.py`)

Key facts: production must use a durable checkpointer (this repo uses `AsyncPostgresSaver` — call it with `await graph.ainvoke(...)` / `await graph.aget_state(...)`, never the sync variants from the event-loop thread); `thread_id` must be stable and <255 chars and must not contain `:` (it is embedded in Telegram callback_data parsed by `.split(":")` — this repo uses `_` as the separator).

## Streaming (TASK_007)

- LangGraph streaming: https://docs.langchain.com/oss/python/langgraph/streaming
- `astream` / `astream_events`: https://langchain-ai.github.io/langgraph/how-tos/streaming/
- aiogram edit message: https://docs.aiogram.dev/en/latest/api/methods/edit_message_text.html

Key facts: choose `stream_mode` (`messages` for token-ish, `updates` for node outputs); Telegram has no token stream, so buffer chunks and `edit_message_text` on a throttle (e.g. no more than ~1 edit/second) to avoid 429s.

## Scheduling / proactive worker (TASK_001)

- APScheduler async: https://apscheduler.readthedocs.io/en/3.x/ (use `AsyncIOScheduler`), OR a plain `asyncio` loop with `asyncio.sleep`.
- aiogram send message: https://docs.aiogram.dev/en/latest/api/methods/send_message.html

Key facts: prefer a simple `asyncio` interval loop inside the existing process (one `asyncio.create_task` started next to polling) to avoid a new dependency, unless APScheduler is already available; poll interval ~60s; query due reminders, send, mark delivered, all inside try/except so one failure never kills the loop.

## Database / migrations / semantic search (TASK_001, 002, 003, 004)

- SQLAlchemy 2.0 async ORM: https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html
- Alembic autogenerate + manual migrations: https://alembic.sqlalchemy.org/en/latest/autogenerate.html
- pgvector-python: https://github.com/pgvector/pgvector-python (cosine distance query patterns)
- Gemini embeddings via langchain-google-genai: https://python.langchain.com/docs/integrations/text_embedding/google_generative_ai/

Key facts: `Reminder` needs a new `delivered_at` (nullable timestamptz) column + migration; `JobChunk.embedding` is `Vector(768)` so the embedding model must output 768 dims (confirm `EMBEDDING_MODEL` config); use `embedding.cosine_distance(query_vec)` ordering for semantic case resolution.

## Repo-internal references (read the actual code)

- `docs/ARCHITECTURE_LOCK.md` (v2 — the governing design)
- `docs/DONNA_AGENT_LOOP_REDESIGN.md` (the original target loop, still directionally correct)
- `app/graphs/donna_graph.py` (current graph, tool executors, planner node)
- `app/ai/donna_planner.py` (deterministic + LLM planner, now a fallback)
- `app/tools/save_application_note.py` (the rich save tool — model to copy for new tools)
- `app/db/models.py`, `app/db/repositories.py` (schema + data access)
- `app/agent/jobhunter_agent.py` (`_handle_with_donna_graph` adapter, history wiring)
- `app/main.py` (process wiring: session_factory, checkpointer scope, agent, polling)
- `app/graphs/checkpointing.py` (saver lifecycle)
