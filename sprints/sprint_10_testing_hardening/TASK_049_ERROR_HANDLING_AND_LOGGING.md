# TASK 049 — Error Handling And Logging

## Objective

Implement sanitized logging and safe user-facing error handling.

## Depends On

- Core agent/graph/tool structure exists.

## Allowed Files

```text
app/logging.py
app/utils/sanitization.py
app/agent/result.py
app/graphs/workflow_runner.py
tests/test_logging_and_errors.py
```

## Forbidden Files / Actions

Do not:

- log secrets;
- expose raw stack traces to Telegram user;
- include raw DB URLs in logs;
- add V1 fallback.

## Required Logging Fields

Log sanitized:

```text
request_id
user/chat hash or redacted id
intent
tool selected
workflow status
action_id
error_summary
```

Do not log:

```text
secrets
full token
raw DB URL
huge private payloads
full checkpoint payloads
```

## Safe User Error

User-facing failure should be equivalent to:

```text
I could not complete that safely. Please try again or rephrase the request.
```

## Acceptance Criteria

- logger setup exists;
- sanitization helper exists;
- tests prove secrets are redacted;
- workflow/tool errors become safe summaries;
- no raw traceback in user-facing AgentResult.

## Required Checks

```bash
python -m compileall app
pytest tests/test_logging_and_errors.py
```

## Handoff Update Required

Set next task to:

```text
TASK_050_DEPENDENCY_AND_VERSION_CHECK.md
```
