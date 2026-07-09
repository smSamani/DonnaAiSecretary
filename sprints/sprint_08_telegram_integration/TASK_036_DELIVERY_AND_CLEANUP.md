# TASK 036 — Delivery And Cleanup

## Objective

Implement Telegram delivery layer that converts AgentResult into Telegram messages, cards, and buttons.

## Depends On

- AgentResult exists.
- Presentation card/button contracts exist or are minimally stubbed.

## Allowed Files

```text
app/transport/telegram_delivery.py
app/presentation/cards.py
app/presentation/buttons.py
tests/transport/test_telegram_delivery.py
```

## Forbidden Files / Actions

Do not:

- make business decisions;
- select tools;
- write DB records;
- expose internals;
- overwrite meaningful old messages;
- add V1 fallback.

## Delivery Policy

- Temporary status messages may be edited or deleted.
- Real final results must be sent as new messages/cards.
- If user replied to a message, final result can reply when useful.
- Never replace an older meaningful assistant answer with a new result.

## AgentResult Mapping

Support:

```text
response_text
card
buttons
delivery_mode
reply_to_message_id
cleanup_message_ids
error_summary
```

## Acceptance Criteria

- sends plain text;
- sends card text;
- attaches inline buttons;
- cleans temporary messages where requested;
- handles safe error output;
- no raw stack traces;
- tests mock Telegram bot calls.

## Required Checks

```bash
python -m compileall app
pytest tests/transport/test_telegram_delivery.py
```

## Handoff Update Required

Set next task to:

```text
TASK_037_TELEGRAM_RESILIENCE.md
```
