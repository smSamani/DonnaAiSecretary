# TASK 003 — New Allowlisted Tools: update_case, close_case, delete_case, delete_reminder

## Objective

Add the missing write tools so Donna can update an existing application with a follow-up event, close a case, delete a case, and delete a reminder — each idempotent, audited, and approval-ready. The data model already supports all of this (`JobEvent`, `Job.status`, `Job.update_job`, `Reminder`); only the tools are missing.

## Depends On

- TASK_002 (extraction) is helpful (provides `event_type`, `next_action`) but you can build these tools against explicit args first and let TASK_005 pass extracted data in.

## Why This Must Happen

The audit found: no tool/action to log a follow-up onto an existing case, no close, no delete. `update_job` exists in the repo but nothing calls it for follow-ups; there is no `delete_job` at all; reminders only soft-`cancel`. These tools are the hands the agent (TASK_005) will call.

## Read First (mandatory)

- `REFERENCES.md` → "Database / migrations".
- `app/tools/save_application_note.py` (THE model to copy: idempotency via `build_idempotency_key`, `ActionHistoryService.start_action/mark_success/mark_failure`, request-scoped `session.begin()`, safe failure text). Copy this structure exactly.
- `app/db/repositories.py` (`JobRepository`, `JobEventRepository`, `ReminderRepository`, `ActionHistoryRepository`).
- `app/memory/idempotency.py` (`build_idempotency_key`).
- `app/memory/action_history.py` (`ActionHistoryService`).

## Allowed Files

```text
app/tools/update_case.py            (new)
app/tools/close_case.py             (new: close + delete case)
app/db/repositories.py              (add JobRepository.delete_job, close helper; ReminderRepository.delete_reminder)
tests/tools/test_update_case.py     (new)
tests/tools/test_close_case.py      (new)
```

## Forbidden Files / Actions

Do not:
- Perform destructive deletes without an idempotency key + action-history record.
- Delete the user's real data during testing (tests use SQLite temp DBs).
- Bypass the approval boundary (these tools EXECUTE the write; approval is enforced by the agent/graph in TASK_005 — but each tool must be safe to call only after approval).

## Requirements (step by step)

### 1. Repository additions (`app/db/repositories.py`)

- `JobRepository.close_job(self, job_id, status="closed") -> Optional[Job]`: `update_job(job_id, status=status)`.
- `JobRepository.delete_job(self, job_id) -> bool`: delete the Job and its children (`JobEvent`, `Contact`, `JobChunk`, `JobAlias`, `RawInput` links, dependent `Reminder`s or null their `job_id`). Do it in dependency order or rely on FK cascade — **check the FK definitions**; if cascades are not set, delete children explicitly first. Return True if a row was deleted.
- `ReminderRepository.delete_reminder(self, reminder_id) -> bool`: hard delete a reminder row. (Keep the existing soft `cancel_reminder` too.)

### 2. `app/tools/update_case.py` — `UpdateCaseTool`

Mirror `SaveApplicationNoteTool` structure. Input dataclass:
```python
@dataclass
class UpdateCaseInput:
    user_id: str; chat_id: str; message_id: str
    job_id: str                      # resolved case (see TASK_004)
    event_type: str                  # follow_up_email | phone_call | interview | note | status_change
    summary: str
    content: Optional[str] = None
    job_field_updates: Dict[str, Any] = field(default_factory=dict)  # e.g. {"status": "interviewing", "last_contacted_at": ...}
```
Behavior:
- Idempotency key: `action_type="update_case"`, plus user/chat/message id.
- Start action history; on duplicate succeeded → return the prior result.
- Create a `JobEvent(job_id, event_type, summary, content)`.
- If `job_field_updates` present → `JobRepository.update_job(job_id, **job_field_updates)` (allowlist the updatable fields: status, location, work_mode, next_action, next_action_at, last_contacted_at, contact_*). Reject unknown keys.
- Optionally create a semantic `JobChunk` from `content` for recall.
- Mark success with an after-snapshot; on error, mark failure with sanitized summary and return safe output.

### 3. `app/tools/close_case.py` — `CloseCaseTool` and `DeleteCaseTool`

- `CloseCaseTool.execute(CloseCaseInput{user_id, chat_id, message_id, job_id, status="closed"})`: idempotent; sets `Job.status`; logs a `JobEvent(event_type="status_change", summary="Case closed")`; action history.
- `DeleteCaseTool.execute(DeleteCaseInput{..., job_id})`: idempotent; hard-deletes via `JobRepository.delete_job`; action history records the deletion (store enough in the before-snapshot to be auditable). This is destructive — it must only ever be invoked after approval (enforced in TASK_005), but the tool itself still records the action.

### 4. Reminder delete

Add a thin `reminder_action` variant or extend `ReminderActionTool` (in `app/tools/reminder_actions.py`) to support `action_type="delete"` → `ReminderRepository.delete_reminder`. Keep existing `mark_done`/`cancel`. Idempotent (deleting an already-deleted reminder is a safe no-op returning success).

## Acceptance Criteria

- `UpdateCaseTool` on an existing job creates exactly one `JobEvent`, applies allowlisted field updates, and is idempotent across duplicate message ids.
- Unknown `job_field_updates` keys are ignored/rejected, not written.
- `CloseCaseTool` sets `status="closed"` and logs a status_change event; duplicate close is safe.
- `DeleteCaseTool` removes the job and its children; a second delete is a safe no-op.
- `delete_reminder` removes the row; deleting a missing reminder returns success without error.
- Every tool records an action-history row (succeeded/failed) and never leaks internals.

## Tests Required

`tests/tools/test_update_case.py`, `tests/tools/test_close_case.py` (SQLite temp DB):
- update: creates event + updates fields + idempotent + rejects unknown fields.
- close: sets status + logs event + idempotent.
- delete case: removes job + children + idempotent.
- delete reminder: removes + idempotent + safe on missing.

## Rollback

These are additive tools; nothing calls them until TASK_005 wires them into the agent behind approval. Safe to land independently.

## Handoff Update Required

Update STATUS.md/HANDOFF.md with the exact tool input/output shapes so TASK_005 can bind them.

## Prompt To Use

```text
Read control files, GOAL.md, REFERENCES.md, this task, and app/tools/save_application_note.py
as the structural template. Implement ONLY TASK 003: update_case, close_case, delete_case,
delete_reminder — each idempotent + audited, copying the save-tool pattern. SQLite tests only;
never touch real data. Run tests + secret scan. Update STATUS and HANDOFF.
```
