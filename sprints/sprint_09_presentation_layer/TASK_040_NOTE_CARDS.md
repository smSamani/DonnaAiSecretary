# TASK 040 — Note Cards

## Objective

Implement clean application note saved cards.

## Depends On

- TASK 039 complete.

## Allowed Files

```text
app/presentation/note_cards.py
app/presentation/cards.py
tests/presentation/test_note_cards.py
```

## Forbidden Files / Actions

Do not:

- call Telegram API;
- write DB records;
- expose internals;
- add V1 fallback.

## Required Card Example

```text
📝 Application note saved

Company
Driving Test Success Limited

Role
Technical Development Executive

Memory updated
Saved as a new application for future recall.
```

## Supported Cases

- new application saved;
- existing application updated;
- correction saved;
- saved with warnings;
- ambiguous save not executed and clarification required.

## Acceptance Criteria

- card includes company;
- card includes role when available;
- card says memory updated only after successful write;
- no debug labels;
- output English by default;
- tests pass.

## Required Checks

```bash
python -m compileall app
pytest tests/presentation/test_note_cards.py
```

## Handoff Update Required

Set next task to:

```text
TASK_041_REMINDER_CARDS.md
```
