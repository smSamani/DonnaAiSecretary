# TASK 033 — Telegram Handlers Transport Only

## Objective

Implement Telegram message handlers that only translate Telegram updates into AgentRequest and pass AgentResult to delivery.

## Depends On

- TASK 032 complete.
- AgentRequest and AgentResult exist.
- Telegram delivery interface exists or can be stubbed.

## Allowed Files

```text
app/transport/telegram_handlers.py
app/transport/telegram_types.py
app/agent/request.py
tests/transport/test_telegram_handlers.py
```

## Forbidden Files / Actions

Handlers must not:

- make business decisions;
- select tools;
- resolve memory context;
- write to DB;
- call repositories directly;
- format business cards directly;
- add V1 fallback.

## Required Behavior

- handle text messages;
- handle reply metadata extraction at transport level;
- enforce authorized user guard;
- create AgentRequest;
- call JobHunterAgent;
- pass AgentResult to TelegramDelivery.

## AgentRequest Mapping

Map:

```text
user_id
chat_id
message_id
text
input_type
reply_to_message_id
reply_summary
locale_hint
timezone
metadata
```

## Acceptance Criteria

- handler creates correct AgentRequest;
- unauthorized user rejected safely;
- no DB/tool calls from handler;
- handler test proves transport-only behavior;
- no Telegram-specific objects stored in AgentRequest.

## Required Checks

```bash
python -m compileall app
pytest tests/transport/test_telegram_handlers.py
```

## Handoff Update Required

Set next task to:

```text
TASK_034_CALLBACKS_AND_BUTTONS.md
```
