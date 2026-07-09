# TASK 039 — CardPayload Contract

## Objective

Define a provider-independent card payload contract for user-facing outputs.

## Depends On

- AgentResult exists.
- ButtonSpec exists or will be defined here.

## Allowed Files

```text
app/presentation/cards.py
app/presentation/buttons.py
app/agent/result.py
tests/presentation/test_card_payload.py
```

## Forbidden Files / Actions

Do not:

- call Telegram API;
- add DB logic;
- add graph logic;
- expose internals;
- add V1 fallback.

## Required Contract

Create typed structures for:

```text
CardPayload
CardSection
ButtonSpec
```

Suggested fields:

```text
title
subtitle
sections
footer
style
related_job_id
related_reminder_id
related_action_id
buttons
metadata
```

## Rules

- Card contract must not depend on Telegram classes.
- Buttons must be compact and safe.
- User-facing language defaults to English.
- No raw SQL, stack traces, graph node names, or checkpoint payloads.

## Acceptance Criteria

- card payload serializes;
- button spec validates safe callback data;
- no Telegram dependency;
- tests pass.

## Required Checks

```bash
python -m compileall app
pytest tests/presentation/test_card_payload.py
```

## Handoff Update Required

Set next task to:

```text
TASK_040_NOTE_CARDS.md
```
