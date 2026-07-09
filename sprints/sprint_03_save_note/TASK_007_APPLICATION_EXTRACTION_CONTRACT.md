# TASK 007 — Application Extraction Contract

## Objective

Define structured output contract for application/job note extraction.

## Allowed Files

```text
app/ai/extraction.py
app/tools/save_application_note.py
tests/ai/
```

## Requirements

Implement `ApplicationExtraction` with fields:

- company_name
- role_title
- location
- work_mode
- employment_type
- salary_range
- status
- contact_name
- contact_role
- contact_email
- contact_phone
- source_url
- source_platform
- key_requirements
- user_strengths
- user_gaps
- best_experience_to_mention
- best_project_to_mention
- next_action
- suggested_reminder_text
- suggested_reminder_time
- confidence
- evidence

## Acceptance Criteria

- model validates good payloads;
- company field can be explicit;
- confidence is bounded 0..1;
- no DB writes.
