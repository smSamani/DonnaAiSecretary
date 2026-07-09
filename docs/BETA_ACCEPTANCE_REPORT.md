# V3 Beta Acceptance Report

## Status
**PASSED** — Local Real Runtime Wiring

## Successes
1. **Real Postgres + pgvector**: Application successfully connects to a live PostgreSQL database and uses the `pgvector` extension for semantic embedding tables.
2. **Real LangGraph Checkpointing**: Checkpointing successfully utilizes `AsyncPostgresSaver` from `langgraph-checkpoint-postgres`, correctly resuming stateful workflows like multi-turn reminder creation.
3. **Real Telegram Integration**: The aiogram polling loop correctly initializes, authenticates the specified bot token, restricts usage via `ALLOWED_TELEGRAM_USER_IDS`, and successfully dispatches structured `NoteCard` HTML to Telegram.
4. **Real LLM Key Rotation**: The system successfully parses multiple `GEMINI_API_KEY_` configurations and correctly integrates LangChain's `.with_fallbacks()` mechanism to rotate API keys when rate-limited.
5. **Main Pipeline Assembly**: `app/main.py` successfully boots all nodes, tools, and the async database engine in a single real lifecycle.

## Known Limitations & Required Fixes

1. **SQLAlchemy Session Lifecycle (Critical)**
   - *Current State:* `app/main.py` initializes tools (e.g. `SaveNoteTool`) with a single global `AsyncSession` at startup.
   - *Problem:* SQLAlchemy async sessions are not thread-safe across multiple concurrent requests.
   - *Fix:* Refactor tools to accept an `async_sessionmaker` factory, or inject a fresh session into the graph context on every Telegram message.

2. **AI Dispatcher Workflow (Pending)**
   - *Current State:* `JobHunterAgent` uses a real LangChain LLM to classify user intents via `AgentRouter`, but then manually maps this to the respective tools (`self._handle_save_note`).
   - *Problem:* Full agentic autonomy is not yet realized. The agent should eventually use a dynamic tool-calling loop.
   - *Fix:* Replace the manual routing loop in `JobHunterAgent` with a fully ReAct or compiled LangGraph dispatch node.

3. **Timezone Awareness in Agent LLM**
   - *Current State:* Time parsing via Python `dateutil` works securely behind the agent boundary.
   - *Problem:* When LLMs directly inject ISO strings, they sometimes lack context of the user's `APP_TIMEZONE`.
   - *Fix:* Ensure the system prompt injects the current local time context dynamically on every turn.

## Conclusion
The application is **Local-Beta Ready**. It is capable of receiving real Telegram messages, passing them to real LLM providers, and persisting the state to real PostgreSQL tables. Once the SQLAlchemy session lifecycle is patched for concurrency, it will be Production Ready.
