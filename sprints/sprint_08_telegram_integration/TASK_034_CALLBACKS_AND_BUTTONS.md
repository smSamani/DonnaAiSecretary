# TASK 034 — Callbacks And Buttons

## Objective

Implement Telegram callback handling and safe button payload parsing.

## Depends On

- TASK 033 complete.
- Presentation button specs exist or can be minimally defined.

## Allowed Files

```text
app/transport/telegram_callbacks.py
app/presentation/buttons.py
app/agent/request.py
tests/transport/test_telegram_callbacks.py
tests/presentation/test_buttons.py
```

## Forbidden Files / Actions

Do not:

- execute business action inside callback handler;
- write to DB from callback handler;
- put raw user text in callback data;
- put secrets in callback data;
- put long JSON in callback data;
- add V1 fallback.

## Required Callback Formats

Support parsing:

```text
agent:int:confirm:<thread_id>
agent:int:cancel:<thread_id>
agent:rem:done:<reminder_id>
agent:rem:edit_time:<reminder_id>
agent:rem:cancel:<reminder_id>
agent:ctx:job:<job_id>
```

## Behavior

- callback handler creates AgentRequest with `input_type="callback"`;
- callback_data passed safely;
- Agent owns decision/action;
- callback response delivered through TelegramDelivery.

## Button Rules

Buttons should be compact and explicit:

```text
Confirm
Edit time
Cancel
Mark Done
Edit Time
Cancel Reminder
View Context
```

## Acceptance Criteria

- valid callback parsed;
- invalid callback rejected safely;
- callback handler is transport-only;
- button payload length safe;
- no raw user text/secrets in callback data.

## Required Checks

```bash
python -m compileall app
pytest tests/transport/test_telegram_callbacks.py tests/presentation/test_buttons.py
```

## Handoff Update Required

Set next task to:

```text
TASK_035_REPLY_CONTEXT_CAPTURE.md
```
