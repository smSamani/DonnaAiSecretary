# TASK 005 Handback — Bounded Tool-Calling Agent Core

Date: 2026-07-09

## Official docs reviewed

- LangChain tools: https://docs.langchain.com/oss/python/langchain/tools
  - Tools are schema-backed callables; names should be provider-safe (`snake_case`).
  - Pydantic schemas can define tool arguments.
- LangGraph Graph API: https://docs.langchain.com/oss/python/langgraph/graph-api
  - `StateGraph` nodes share state and `add_conditional_edges` routes by a routing function result.
- LangGraph interrupts: https://docs.langchain.com/oss/python/langgraph/interrupts
  - Resume with `Command(resume=...)`.
  - Interrupt payloads must be JSON-serializable.
  - Side effects before an interrupt must be idempotent or moved after approval.
- LangGraph persistence: https://docs.langchain.com/oss/python/langgraph/persistence
  - Checkpointers persist thread-scoped state for interrupt/resume.
  - `thread_id` must stay short for Postgres-backed checkpointers.

Installed local versions checked with `.venv/bin/python -m pip show`: LangChain 0.3.30,
LangGraph 0.6.11, langchain-google-genai 2.1.12, SQLAlchemy 2.0.51, pgvector 0.4.2.

## Graph nodes

`context_retrieval -> agent -> approval_prepare? -> approval_interrupt? -> tool_execution -> observation -> agent -> final_response -> response_guardrail -> persistence`

Conditional routing:

- no tool calls -> `final_response`
- read tool -> `tool_execution`
- write/destructive tool -> `approval_prepare`
- native Python 3.11+ approval -> `approval_interrupt` with `interrupt(payload)`
- local Python 3.9 fallback -> returns approval buttons and executes only on callback
- iteration cap reached -> `final_response`

## State shape

`DonnaAgentState` fields include:

- identity: `user_id`, `chat_id`, `message_id`, `user_text`, `input_type`, `timezone`
- thread: `graph_thread_id`
- loop: `messages`, `iteration`, `max_iterations`, `force_stop`
- case context: `active_job_id`, `reply_company`
- tools: `tool_calls`, `pending_tool_call`, `tool_result`, `observations`
- approval: `pending_workflow`, `approval_required`, `interrupt_type`, `interrupt_payload`, `buttons`
- output: `final_response`, `errors`

## Flags

- `USE_DONNA_GRAPH`: outer graph switch.
- `USE_DONNA_AGENT`: selects the new bounded tool-calling agent when DonnaGraph is on.
- `DONNA_MAX_AGENT_ITERATIONS`: hard cap for the tool loop, default `4`.

Rollback: set `USE_DONNA_AGENT=false`; for a larger rollback set `USE_DONNA_GRAPH=false`.

## Approval payload schema

```json
{
  "type": "agent_write_approval",
  "allowed_decisions": ["approve", "reject"],
  "workflow_id": "user_chat",
  "action_type": "save_application",
  "summary": "Save the application for Steel Door.",
  "args": {},
  "destructive": false,
  "buttons": [[{"text": "Confirm", "callback_data": "agent:int:confirm:user_chat"}]]
}
```

`workflow_id` uses `_` and never `:` so Telegram callback parsing with `data.split(":")` remains safe.
Buttons are produced through `build_interrupt_keyboard(...)` and converted back to `ButtonSpec` by
the adapter before delivery.
