# TASK 044 — Error And Clarification Cards

## Objective

Implement safe user-facing cards for errors and clarification requests.

## Depends On

- TASK 039 complete.

## Allowed Files

```text
app/presentation/clarification_cards.py
app/presentation/error_cards.py
app/presentation/buttons.py
tests/presentation/test_error_and_clarification_cards.py
```

## Forbidden Files / Actions

Do not:

- expose stack traces;
- expose raw SQL;
- expose graph node names;
- expose checkpoint payloads;
- expose secrets;
- add V1 fallback.

## Required Clarification Types

```text
missing_reminder_time
ambiguous_company
company_context_mismatch
destructive_action_confirmation
ambiguous_reminder_target
unsupported_action
safe_failure
```

## Required Examples

### Missing time

```text
What time should I remind you?
```

### Company mismatch

```text
I found a different company in your note.

Save as:
[Driving Test Success Limited]
[Attach to Steel Door]
[Cancel]
```

### Unsupported action

```text
I cannot do that action yet. I can save a note, create a reminder, or answer questions about saved applications.
```

### Safe failure

```text
I could not complete that safely. Please try again or rephrase the request.
```

## Acceptance Criteria

- all clarification types supported;
- buttons are safe;
- no internals;
- no stack traces;
- English output;
- tests pass.

## Required Checks

```bash
python -m compileall app
pytest tests/presentation/test_error_and_clarification_cards.py
```

## Handoff Update Required

Set next task to:

```text
TASK_045_PRESENTATION_TESTS.md
```
