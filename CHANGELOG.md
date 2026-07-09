# Changelog

All notable changes to this project will be documented in this file.

## [v3.0.0-beta.1] - 2026-07-06

### V3 Beta Features
- **Clean Agent-first architecture**: Centralized `JobHunterAgent` orchestrates incoming messages using tool selection and explicit states.
- **PostgreSQL memory**: Built a robust Postgres-backed data layer (SQLAlchemy + Alembic) mapping `User`, `ApplicationNote`, `Reminder`, and `TimelineEvent` entities.
- **LangGraph workflows**: Implemented stateful workflows (`WorkflowRunner`, `ReminderGraph`, `ReminderActionGraph`) supporting pausing/resuming state for user interrupts (e.g. asking for missing time).
- **Telegram UX**: Created pure transport-layer handlers parsing Telegram messages to standard `AgentRequest` objects and returning interactive HTML cards (`AgentResult`).
- **Context Management**: The `ContextResolver` prioritizes explicit mentions and Telegram reply contexts above standard "active" memory to intelligently bind notes/reminders.
- **save/read/reminder/mark done flows**:
  - Save note: Persists free-form updates to job applications.
  - Read memory: Retrieves stored context for user queries.
  - Create reminder: Parses relative dates ("tomorrow at 10") into structured events with Telegram inline button confirmations.
  - Mark done: Handles callback payloads to update reminder statuses.

### Known Limitations
- Testing environment runs in a simulated state (`aiosqlite`) and mocks third-party dependencies (like `langgraph` and `aiogram`) if they are absent to prevent breaking initial setup.
- The AI dispatcher currently uses basic keyword matching routing pending the integration of the true LangChain AI routing node.
- Semantic vector updates (`pgvector`) are schema-ready but depend on upcoming background workers to populate embeddings.
- No actual V1 fallback mechanism remains.
