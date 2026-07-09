# Do Not Do

This file exists to prevent accidental scope drift.

## Never Do These

- Do not rebuild V1.
- Do not include V1 as fallback.
- Do not route unsupported actions to legacy code.
- Do not put business logic in Telegram handlers.
- Do not let active context override explicit company in the new message.
- Do not save notes to a guessed company when target is ambiguous.
- Do not make one huge all-in-one Agent with uncontrolled loops.
- Do not use raw LLM text for DB writes without validation.
- Do not commit secrets.
- Do not show stack traces to the Telegram user.
- Do not expose model reasoning.
- Do not make sweeping refactors outside the current task.
- Do not change architecture unless the task explicitly says so.
- Do not implement future features during beta foundation.

## Postpone These Until Later

- Voice transcription.
- Document upload processing.
- Gmail integration.
- Calendar integration.
- Dashboard.
- Analytics page.
- Advanced undo.
- Multi-user admin.
- Deployment automation beyond basic health checks.

## If A Model Wants To Change Scope

It must write:

```markdown
## Scope Change Request

### Current task
...

### Proposed change
...

### Why needed
...

### Risk
...

### Recommendation
...
```

Then stop.
