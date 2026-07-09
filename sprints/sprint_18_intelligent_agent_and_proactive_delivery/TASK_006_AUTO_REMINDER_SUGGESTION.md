# TASK 006 — Auto-Reminder Suggestion from Content

## Objective

When a saved application or a follow-up message implies a future action ("call back next week", "they said they'll decide by Friday"), Donna proactively **proposes** a reminder linked to that case (approval card), and on approval creates a `Reminder` with `job_id` set — so the proactive worker (TASK_001) later delivers it with case context.

## Depends On

- TASK_001 (delivery), TASK_002 (extraction gives `next_action`, `next_action_at_local`), TASK_005 (agent proposes/approves), TASK_003/004 (case link).

## Why This Must Happen

Feature #3 has two halves: creating the reminder from content, and delivering it. TASK_001 delivers; this task creates the reminder automatically from detected intent, linked to the job, with human approval.

## Read First (mandatory)

- `app/ai/extraction.py` (`next_action`, `next_action_at_local`) — from TASK_002.
- `app/tools/create_reminder.py` (creation; ensure it can set `job_id` and persist `chat_id`/`user_id` in metadata per TASK_001's chat-resolution note).
- TASK_005's agent loop + approval interrupt.

## Allowed Files

```text
app/graphs/donna_agent.py        (agent: turn extraction.next_action into a proposed create_reminder tool call)
app/tools/create_reminder.py     (accept optional job_id + persist chat/user in metadata for delivery)
app/db/repositories.py           (ReminderRepository.create_reminder already takes **kwargs incl job_id)
tests/e2e/test_auto_reminder_suggestion.py  (new)
```

## Forbidden Files / Actions

Do not:
- Create a reminder without approval.
- Create a reminder when no clear future action/date is present (avoid noise).
- Print secrets.

## Requirements (step by step)

1. **Extraction already yields** `next_action` + `next_action_at_local` (TASK_002). In the agent (TASK_005), after a save/update where `next_action_at_local` is present and confidence is adequate, the agent should propose a `create_reminder(task=next_action, when_local=next_action_at_local, job_id=<resolved>)` as a WRITE tool call → approval card.
2. **create_reminder must persist the link + delivery routing:** ensure `CreateReminderTool` sets `job_id` on the `Reminder`, and stores `chat_id`/`user_id` in `reminder.metadata_json` so TASK_001's worker can resolve the destination chat and TASK_001's summary card can join the job.
3. **Approval copy:** the proposed card should read naturally, e.g. "Want me to remind you to follow up with Steel Door next Tuesday at 10:00?" with Confirm/Cancel.
4. **De-dupe:** do not propose a duplicate reminder if an open reminder already exists for the same job + similar task/time (check via `ReminderRepository.list_for_job`).
5. **Manual reminders unaffected:** "remind me tomorrow at 10 to X" still works and simply has no `job_id`.

## Acceptance Criteria

- A follow-up implying "next week" produces a proposed reminder card linked to the correct job; on approve, a `Reminder(job_id=…, metadata has chat/user)` is created.
- No reminder is created without approval.
- No proposal when there is no future action/date.
- No duplicate proposal when an equivalent open reminder already exists for the job.
- The created reminder is later delivered by TASK_001's worker with the job summary.

## Tests Required

`tests/e2e/test_auto_reminder_suggestion.py` (scripted LLM + SQLite):
- implied follow-up → proposed → approved → reminder with job_id + metadata.
- no future action → no proposal.
- duplicate suppression.
- end-to-end: created reminder is picked up by the delivery worker tick with a job summary.

## Rollback

Gated by `USE_DONNA_AGENT`. If noisy, add `config.auto_reminder_suggestions_enabled` (default true) to disable just this behavior without disabling the agent.

## Handoff Update Required

Update STATUS.md/HANDOFF.md.

## Prompt To Use

```text
Read control files, GOAL.md, this task, TASK_001, TASK_002, TASK_005. Implement ONLY TASK 006:
auto-propose a case-linked reminder from extracted next-action, approval-gated, de-duped, with
chat/user + job_id persisted for delivery. Scripted-LLM + SQLite tests. Run tests + secret scan.
Update STATUS and HANDOFF.
```
