# TASK 007 — Streaming Responses (LangGraph → progressive Telegram edits)

## Objective

Add optional streaming so long replies appear progressively instead of after a long pause. Telegram has no token stream, so stream via LangGraph `astream`/`astream_events` and surface it as **throttled `edit_message_text` updates** to a placeholder message. Behind `DONNA_STREAMING_ENABLED` (default off).

## Depends On

- TASK_005 (the agent graph is what we stream).

## Why This Must Happen

The user explicitly asked for streaming (available in the current LangGraph). It improves perceived latency for the longer, tool-using answers the new agent produces.

## Read First (mandatory)

- `REFERENCES.md` → "Streaming".
- `app/transport/telegram_delivery.py` (how messages are sent/edited).
- The installed LangGraph streaming API (`graph.astream(..., stream_mode=...)`).

## Allowed Files

```text
app/graphs/donna_agent.py            (expose an async streaming entrypoint)
app/agent/jobhunter_agent.py         (return a stream when enabled)
app/transport/telegram_delivery.py   (progressive edit sender, throttled)
app/transport/telegram_handlers.py   (use the streaming delivery when enabled)
app/config.py                        (DONNA_STREAMING_ENABLED)
tests/transport/test_streaming_delivery.py  (new)
docs/RUNTIME_CONFIGURATION.md
```

## Forbidden Files / Actions

Do not:
- Exceed Telegram edit rate limits (throttle to ~1 edit/sec; batch chunks).
- Start a second poller or change auth/timeout guards.
- Break non-streaming delivery (must remain the default).
- Leak internal node names/tool payloads into the streamed text (only stream final-response tokens/content, not raw tool observations).

## Requirements (step by step)

1. **Streaming entrypoint:** in the agent graph, add an async generator that yields user-facing text increments for the FINAL response only (use `stream_mode="messages"` filtered to the final_response node, or accumulate the final AI message tokens). Do not stream approval/tool internals.
2. **Progressive delivery:** in `TelegramDelivery`, add `async def deliver_streaming(chat_id, stream)`:
   - send a placeholder ("…") to get a `message_id`;
   - accumulate chunks; every ~1s or ~N chars, `edit_message_text` with the accumulated text (sanitized, HTML-safe like the existing sender);
   - on completion, do a final edit with the full text + any buttons;
   - handle Telegram 429/`message is not modified` errors gracefully (skip/backoff).
3. **Handler wiring:** when `DONNA_STREAMING_ENABLED` and the turn is a normal message producing a conversational/final answer (not an interrupt/approval), use `deliver_streaming`; otherwise use the existing `deliver`.
4. **Fallback:** if streaming errors at any point, fall back to sending the final text once. Never lose the reply.

## Acceptance Criteria

- With the flag off, delivery is byte-for-byte the current behavior.
- With the flag on, a long reply updates the same message progressively and ends with the complete, correctly formatted text + buttons.
- Edit throttling prevents 429s (verify the sender coalesces chunks).
- Approval cards and tool steps are NOT streamed as raw text.
- Streaming failure degrades to a single final send.

## Tests Required

`tests/transport/test_streaming_delivery.py` (fake bot recording send/edit calls):
- placeholder then progressive edits then final edit with buttons.
- throttle coalesces rapid chunks into fewer edits.
- error on an edit → falls back to a single final send.
- flag off → uses non-streaming path.

## Rollback

`DONNA_STREAMING_ENABLED=false` + restart. Non-streaming path is the default and untouched.

## Handoff Update Required

Update STATUS.md/HANDOFF.md.

## Prompt To Use

```text
Read control files, GOAL.md, REFERENCES.md, this task, TASK_005. Read the LangGraph streaming +
aiogram edit_message docs for the INSTALLED versions and record what you used. Implement ONLY TASK 007:
optional streaming via throttled Telegram edits, behind DONNA_STREAMING_ENABLED, streaming only the
final response, with a safe fallback. Fake-bot tests. Run tests + secret scan. Update STATUS and HANDOFF.
```
