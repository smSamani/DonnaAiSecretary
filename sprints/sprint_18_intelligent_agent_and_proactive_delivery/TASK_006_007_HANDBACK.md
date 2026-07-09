# TASK 006/007 Handback

Date: 2026-07-09

## Official docs reviewed

- LangGraph streaming: https://docs.langchain.com/oss/python/langgraph/streaming
  - Graphs expose async `astream(...)`.
  - `messages` mode streams LLM token/message chunks with metadata.
  - Streaming can be filtered so only user-facing final content is surfaced.
- aiogram `editMessageText`: https://docs.aiogram.dev/en/latest/api/methods/edit_message_text.html
  - `bot.edit_message_text(...)` accepts `chat_id`, `message_id`, `text`, `parse_mode`, and
    `reply_markup`.
  - Successful edits return a `Message` for normal bot messages.
  - Text length is 1-4096 characters after entity parsing.

## TASK 006

Auto-reminder suggestions are implemented in `app/graphs/donna_agent.py` and are gated by
`config.auto_reminder_suggestions_enabled`.

Behavior:

- After successful `save_application` or `update_case`, if the observation has `job_id`,
  `next_action`, and `next_action_at_local`, Donna proposes a linked `create_reminder`.
- The proposal reuses the existing write approval path. No reminder is created until Confirm.
- Duplicate pending reminders for the same job/task/date suppress the proposal.
- The `create_reminder` wrapper maps `when_local -> time_text` and `job_id -> target_job_id`.

## TASK 007

Streaming is gated by `config.donna_streaming_enabled`.

Behavior:

- `TelegramDelivery.deliver_streaming(...)` sends a placeholder, then throttles progressive
  `edit_message_text` updates, then performs a final edit with any typed buttons.
- The text handler uses streaming only for normal non-interrupt/non-approval final answers.
- On streaming edit failure, delivery falls back to one normal final send.
- Flag off keeps the existing `deliver(...)` path.

## Verification

- TASK 006 tests: `tests/e2e/test_auto_reminder_suggestion.py`
- TASK 007 tests: `tests/transport/test_streaming_delivery.py`
