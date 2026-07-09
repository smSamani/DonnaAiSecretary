# Backlog

## Beta Scope

### Foundation

- Create clean project skeleton.
- Add config loading.
- Add logging setup.
- Add `.env.example`.
- Add base README.
- Add docs folder.
- Add tests folder.

### Data Model

- Add DB session setup.
- Add core models:
  - jobs
  - job_aliases
  - contacts
  - job_events
  - reminders
  - raw_inputs
  - job_chunks
  - conversation_timeline
  - durable_action_history
- Add migrations.
- Add repository layer.
- Add DB smoke script.

### Agent

- Add AgentRequest.
- Add AgentResult.
- Add ToolDefinition.
- Add ToolRegistry.
- Add JobHunterAgent skeleton.
- Add IntentRouter skeleton.
- Add policies.

### Memory

- Add WorkingMemory.
- Add ConversationTimeline repository.
- Add ContextResolver.
- Add explicit-company-over-active-context tests.

### Tools

- ReadApplicationMemory.
- SaveApplicationNote.
- CreateReminder.
- ReminderAction Mark Done.

### Graphs

- Base graph state.
- Workflow runner.
- Save note graph.
- Reminder graph with interrupt.
- Reminder action graph.

### Telegram

- aiogram/FastAPI startup.
- Auth guard.
- Polling startup resilience.
- Handlers convert Telegram update to AgentRequest only.
- Delivery converts AgentResult to Telegram response.
- Callback handling.
- Reply context capture.

### Presentation

- Clean note cards.
- Clean reminder cards.
- Clean action cards.
- Clean read-only answer cards.
- Buttons.

### Tests

- Context switch tests.
- Reminder interrupt tests.
- Idempotency tests.
- Telegram handler transport-only tests.
- Secret scan.

## Later Scope

- Voice.
- Document upload.
- Gmail.
- Calendar.
- Dashboard.
- Analytics.
- Advanced undo.
- Deployment pipeline.
