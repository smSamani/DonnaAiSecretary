# TASK 043 — Answer Cards

## Objective

Implement clean read-only answer cards for application memory questions.

## Depends On

- TASK 039 complete.
- ReadApplicationMemory tool result shape exists.

## Allowed Files

```text
app/presentation/answer_cards.py
tests/presentation/test_answer_cards.py
```

## Forbidden Files / Actions

Do not:

- write DB records;
- call Telegram API;
- call LLM directly;
- hallucinate facts;
- add V1 fallback.

## Required Card Example

```text
📌 Steel Door Company Limited

What we know
The application handler is out of office and is expected to reply by email early next week.

Contact
Jordan
01785 526016

Open reminder
Follow up Monday at 08:00 if no email arrives.
```

## Supported Cases

- company summary;
- contact answer;
- open reminder answer;
- no saved memory;
- ambiguous target clarification-ready answer.

## Acceptance Criteria

- facts come from tool result only;
- no invented details;
- no debug labels;
- no internals;
- English output;
- tests pass.

## Required Checks

```bash
python -m compileall app
pytest tests/presentation/test_answer_cards.py
```

## Handoff Update Required

Set next task to:

```text
TASK_044_ERROR_AND_CLARIFICATION_CARDS.md
```
