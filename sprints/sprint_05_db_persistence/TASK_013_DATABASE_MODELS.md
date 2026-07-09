# TASK 013 — Database Models

## Objective

Create SQLAlchemy 2.x typed ORM models for the V3 business database.

This task defines the data shape only. Do not implement repositories, tools, Telegram logic, or migrations in this task unless necessary for model import tests.

## Depends On

- Sprint 01 to Sprint 04 completed or skeleton-ready.
- `app/db/` package exists.

## Allowed Files

```text
app/db/models.py
app/db/__init__.py
tests/db/test_models_import.py
```

Optional only if project structure requires:

```text
tests/db/__init__.py
```

## Forbidden Files / Actions

Do not:

- implement Telegram logic;
- implement tools;
- implement repositories;
- implement Alembic migration files;
- connect to a real DB;
- add V1 fallback;
- hardcode database URL;
- store business truth in LangGraph checkpoint state.

## Required Models

Create models for:

```text
jobs
job_aliases
contacts
job_events
reminders
raw_inputs
job_chunks
conversation_timeline
durable_action_history
```

## Model Requirements

Use SQLAlchemy 2.x typed declarative style where compatible with the chosen version.

Common requirements:

- UUID primary keys.
- `created_at` timestamp.
- `updated_at` timestamp where record can be changed.
- timezone-aware datetime fields.
- useful indexes.
- JSON/JSONB fields for metadata, snapshots, and flexible extracted fields.
- relationships where useful and not overcomplicated.
- enum-like statuses can be string columns for beta unless a stronger enum decision is made.

## Suggested Table Details

### `jobs`

Fields:

```text
id
company_name
role_title
location
work_mode
status
source_url
applied_at
last_contacted_at
next_action
next_action_at
contact_name
contact_email
contact_phone
summary
fit_summary
strengths
gaps
created_at
updated_at
metadata
```

### `job_aliases`

```text
id
job_id
alias
created_at
```

### `contacts`

```text
id
job_id
name
role
email
phone
linkedin_url
notes
created_at
updated_at
metadata
```

### `job_events`

```text
id
job_id
event_type
summary
content
source
occurred_at
raw_input_id
created_at
metadata
```

### `reminders`

```text
id
job_id nullable
task
reminder_at
status
source_message_id
source_summary
contact_name
contact_phone
created_at
updated_at
completed_at
cancelled_at
metadata
```

### `raw_inputs`

```text
id
user_id
chat_id
message_id
input_type
content
source_metadata
created_at
```

### `job_chunks`

```text
id
job_id
raw_input_id nullable
event_id nullable
chunk_text
embedding nullable
metadata
created_at
```

For pgvector, prepare the field in a way that can be completed after dependency/version validation. If exact pgvector SQLAlchemy type is uncertain, document it as `Decision Required` or use a safe temporary nullable JSON/list/text placeholder with a TODO clearly limited to Sprint 05 migration/dependency validation.

### `conversation_timeline`

```text
id
user_id
chat_id
message_id
turn_type
summary
related_job_id
related_reminder_id
related_action_id
reply_to_message_id
metadata
created_at
```

### `durable_action_history`

```text
id
user_id
chat_id
action_type
target_type
target_id
idempotency_key
status
before_snapshot
after_snapshot
metadata
error_summary
created_at
updated_at
```

## Index Requirements

Add indexes for:

```text
jobs.company_name
jobs.status
reminders.reminder_at
reminders.status
conversation_timeline.user_id
conversation_timeline.chat_id
conversation_timeline.message_id
durable_action_history.idempotency_key
durable_action_history.status
```

## Acceptance Criteria

- `app/db/models.py` imports successfully.
- `Base.metadata` includes all required tables.
- Models use typed SQLAlchemy 2.x style or a documented compatible fallback.
- No runtime DB connection is required.
- No secrets.
- No V1 references.
- Test imports model metadata and asserts required table names exist.

## Required Checks

Run:

```bash
python -m compileall app
pytest tests/db/test_models_import.py
```

If pytest is not configured yet, run compileall and document test setup gap in `HANDOFF.md`.

## Handoff Update Required

Update:

```text
sprints/sprint_05_db_persistence/STATUS.md
sprints/sprint_05_db_persistence/HANDOFF.md
```

Set next task to:

```text
TASK_014_ALEMBIC_MIGRATIONS.md
```
