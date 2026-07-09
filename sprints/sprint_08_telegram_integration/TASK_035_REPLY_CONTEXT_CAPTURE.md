# TASK 035 — Reply Context Capture

## Objective

Capture Telegram reply context and store/use it for context resolution.

## Depends On

- TASK 033 complete.
- Conversation timeline repository/service exists.

## Allowed Files

```text
app/transport/telegram_types.py
app/memory/conversation_timeline.py
app/memory/context_resolver.py
tests/transport/test_reply_context.py
tests/memory/test_conversation_timeline.py
```

## Forbidden Files / Actions

Do not:

- make business decisions in transport;
- write unrelated business records;
- store full huge transcripts;
- store secrets;
- add V1 fallback.

## Capture Fields

When user replies to a Telegram message, capture:

```text
reply_to_message_id
original sender type if available
compact text summary
bot card type if available
related job id if available
related reminder id if available
related action id if available
```

## Use Cases

```text
User replies to reminder card: "mark done"
→ target that reminder.

User replies to job note: "remind me about this tomorrow"
→ create reminder linked to replied context.

User replies to bot answer: "save this"
→ save summarized context if safe or ask where to save.
```

## Acceptance Criteria

- reply metadata extracted;
- reply summary is compact;
- related IDs can be preserved when available;
- conversation timeline can record reply relationship;
- context resolver can prefer reply context where relevant.

## Required Checks

```bash
python -m compileall app
pytest tests/transport/test_reply_context.py tests/memory/test_conversation_timeline.py
```

## Handoff Update Required

Set next task to:

```text
TASK_036_DELIVERY_AND_CLEANUP.md
```
