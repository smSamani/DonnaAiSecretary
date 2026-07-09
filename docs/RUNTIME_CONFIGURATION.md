# Runtime Configuration

This document outlines the required and optional configuration for the JobHuntingAiSecretary V3 (Ai Secretary) application.

## Required Environment Variables

- `TELEGRAM_BOT_TOKEN`: The bot token obtained from BotFather. Keep this strictly secret.
- `ALLOWED_TELEGRAM_USER_IDS`: Comma-separated list of Telegram user IDs allowed to interact with the bot.
- `DATABASE_URL`: Connection string for PostgreSQL, e.g., `postgresql+psycopg2://<user>:<pass>@host:port/dbname`. This is the business source of truth.
- `APP_TIMEZONE`: Timezone used for generating and interpreting relative times (e.g., "tomorrow at 10"). Defaults to `Europe/London`.
- `LLM_PROVIDER`: Flexible provider (e.g. `openai`, `anthropic`, `vertex`). Ensure your application provides the proper API keys for whichever provider you specify (e.g. `OPENAI_API_KEY`).
- `LLM_MODEL_ROUTING`: The model to use for classification and tool routing (e.g. `gpt-4o`).
- `LLM_MODEL_EXTRACTION`: The model to use for extracting structured details from notes (e.g. `gpt-4o-mini`).
- `LLM_MODEL_FINAL`: The model to use for generating natural language replies (e.g. `gpt-4o-mini`).
- `EMBEDDING_MODEL`: The model used for generating semantic vectors (e.g. `text-embedding-3-small`).

## Optional Environment Variables

- `LANGGRAPH_CHECKPOINT_DATABASE_URL`: Connection string for a separate PostgreSQL database dedicated to LangGraph checkpointer state. If omitted, the application uses `DATABASE_URL` for checkpointing. In production, checkpointing must be durable; memory-only checkpointing is acceptable only for local tests.
- `TELEGRAM_AGENT_TIMEOUT_SECONDS`: Per-message Telegram handler timeout in seconds. Defaults to `30`.
- `USE_DONNA_GRAPH`: Disabled-by-default DonnaGraph feature flag. Defaults to `false`. Set to `true`, `1`, `yes`, or `on` only during an explicit rollout task after server validation passes.
- `LOG_LEVEL`: Logging verbosity. Options are `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. Defaults to `INFO`.
- `ENVIRONMENT`: Run environment (`development`, `staging`, `production`). Defaults to `development`.

## DonnaGraph Feature Flag

`USE_DONNA_GRAPH=false` is the safe default. With the flag disabled, live Telegram requests continue through the existing `JobHunterAgent` path.

When `USE_DONNA_GRAPH=true`, `JobHunterAgent` invokes the DonnaGraph adapter. The adapter must receive the process LangGraph checkpointer created by `app.graphs.checkpointing.get_checkpoint_saver()` so graph interrupts and resumes use the same durable checkpoint scope as the rest of the runtime.

Do not enable this flag for live beta until:

1. server runtime alignment is complete;
2. server-side deterministic DonnaGraph tests pass;
3. exactly one Telegram poller is running for the bot token;
4. rollback has been verified by setting `USE_DONNA_GRAPH=false` and restarting `jobhunter-ai-v3.service`.

## Security Notes

1. **No V1 Fallback:** The application relies purely on these configuration parameters and will not magically infer paths or legacy config structures.
2. **Secret Redaction:** Bot tokens and other credentials are automatically redacted (partially obfuscated) in all application logs by `app/security.py`. Never expose full tokens.
3. **No Commits:** Do not commit your actual `.env` file or hardcode tokens in the source code.

## Gemini API Key Rotation

The application supports robust fallback and key-rotation for the Gemini LLM provider. This is critical for circumventing transient errors and rate limits gracefully.
- Supply multiple keys in your `.env` file sequentially, such as `GEMINI_API_KEY_1`, `GEMINI_API_KEY_2`, etc.
- The application parses all variables matching the `GEMINI_API_KEY_*` pattern into a secure list.
- When the LLM nodes are initialized (e.g. `get_gemini_llm_with_rotation` in `app/ai/llm_factory.py`), the primary key is wrapped with LangChain's `.with_fallbacks()` using the subsequent keys.
- If an API call fails or encounters a rate limit, LangChain automatically retries using the next available key in the list.
- If all keys fail, the router catches the exception and returns a sanitized "unknown" fallback without logging the actual keys.

## Proactive Reminder Delivery Worker (Sprint 18 / TASK 001)

A background asyncio task started inside `app/main.py`'s checkpoint scope that delivers due
reminders. It **only sends** via the existing bot instance and **never starts a second
Telegram poller**. Delivery is idempotent: it sends only reminders whose `delivered_at` is
NULL and stamps `delivered_at` after a successful send, leaving `status="pending"` so
Mark Done / Cancel still work on the delivered card.

| Env var | Default | Effect |
|---|---|---|
| `REMINDER_WORKER_ENABLED` | `true` | Master switch. `false` disables the worker entirely (reminders are stored but not pushed). |
| `REMINDER_WORKER_INTERVAL_SECONDS` | `60` | Poll interval between due-reminder checks. |
| `REMINDER_WORKER_BATCH_SIZE` | `20` | Max reminders delivered per tick. |

Chat resolution: `CreateReminderTool` stores `{user_id, chat_id}` in the reminder metadata;
the worker sends there. Legacy reminders without metadata fall back to the first id in
`ALLOWED_TELEGRAM_USER_IDS`.

Requires the `03_reminder_delivered_at` migration (`alembic upgrade head`). The column is a
nullable timestamp; the migration is additive and reversible.

**Rollback:** set `REMINDER_WORKER_ENABLED=false` and restart `jobhunter-ai-v3.service`. The
migration can stay in place safely.

## Bounded Donna Agent (Sprint 18 / TASK 005)

`USE_DONNA_AGENT=false` is the safe default. It is only considered when
`USE_DONNA_GRAPH=true`; with `USE_DONNA_AGENT=false`, the Sprint 17.5 DonnaGraph router remains
the rollback path.

When `USE_DONNA_AGENT=true`, Donna uses the bounded tool-calling graph:

- read tools (`extract_application`, `resolve_case`, `read_memory`, `list_inventory`) may run immediately;
- write/destructive tools (`save_application`, `update_case`, `create_reminder`,
  `reminder_action`, `close_case`, `delete_case`) pause for Confirm/Cancel approval;
- the loop stops at `DONNA_MAX_AGENT_ITERATIONS` (default `4`);
- approval callbacks use `agent:int:confirm:<thread_id>` / `agent:int:cancel:<thread_id>`;
  thread ids use `_`, not `:`, and stay within Telegram callback limits.

### Auto Reminder Suggestions

`AUTO_REMINDER_SUGGESTIONS_ENABLED=true` is the default. When Donna saves or updates a case
and the tool observation contains both `next_action` and `next_action_at_local`, the agent
proposes exactly one linked `create_reminder` action. It still requires Confirm/Cancel approval;
no reminder is written automatically. Existing pending reminders for the same job/task/date
suppress duplicate proposals.

Rollback for noisy suggestions: set `AUTO_REMINDER_SUGGESTIONS_ENABLED=false` and restart.

### Streaming Responses

`DONNA_STREAMING_ENABLED=false` is the safe default. When enabled for normal text messages,
long final replies can be delivered through one placeholder message followed by throttled
`edit_message_text` updates. Approval cards, callbacks, and interrupt turns use normal delivery
so raw tool or approval internals are never streamed.

Rollback for streaming: set `DONNA_STREAMING_ENABLED=false` and restart. The non-streaming
delivery path remains the default.

**Agent rollback:** set `USE_DONNA_AGENT=false` and restart `jobhunter-ai-v3.service`. If needed,
set `USE_DONNA_GRAPH=false` to leave the graph path entirely.
