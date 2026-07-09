# TASK 001 — Proactive Reminder Delivery Worker

## Objective

Make Donna message the user on a reminder's due date/time, exactly once, with the reminder task plus a short summary of the linked job (if any). This is currently impossible: `ReminderRepository.list_pending(up_to)` exists but is never called and there is no scheduler.

## Depends On

- Nothing. This is self-contained and does not touch the agent loop. Do it first.

## Why This Must Happen

The product promise is proactive follow-ups ("on the exact date, come and message Soroush with a summary"). Today the bot is purely reactive (Telegram long-polling only). Without a background worker that wakes up on time, no reminder is ever delivered. This task adds the missing runtime component.

## Read First (mandatory)

- `REFERENCES.md` → "Scheduling / proactive worker" and "Database / migrations".
- `app/main.py` (process wiring, the `async with get_checkpoint_saver()` scope, `telegram_app.bot`, `TelegramDelivery`).
- `app/db/models.py` → `Reminder`, `Job`.
- `app/db/repositories.py` → `ReminderRepository` (`list_pending`, `mark_done`), `JobRepository.update_job`.
- `app/transport/telegram_delivery.py` → how a message/card is sent.

## Allowed Files

```text
app/workers/__init__.py                 (new)
app/workers/reminder_delivery.py        (new)
app/presentation/reminder_summary_cards.py  (new)
app/db/models.py                        (add Reminder.delivered_at)
app/db/repositories.py                  (add ReminderRepository.list_due + mark_delivered)
app/db/migrations/versions/<new>.py     (new migration: reminders.delivered_at)
app/config.py                           (add reminder worker config)
app/main.py                             (start the worker task)
.env.example                            (document new env vars)
tests/workers/test_reminder_delivery.py (new)
docs/RUNTIME_CONFIGURATION.md           (document worker + env)
docs/PRODUCTION_RUNBOOK.md              (document worker ops)
```

## Forbidden Files / Actions

Do not:
- Start a second Telegram update poller (only *send* via the existing bot).
- Modify the agent, planner, or graph.
- Delete or mutate business data other than delivery state.
- Print secrets.

## Requirements (step by step)

### 1. Schema: add a delivery marker

- In `app/db/models.py`, add to `Reminder`:
  ```python
  delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
  ```
- Create an Alembic migration that adds `reminders.delivered_at` (nullable `TIMESTAMP WITH TIME ZONE`). Follow the style of existing migrations in `app/db/migrations/versions/`. Provide both `upgrade()` (add column) and `downgrade()` (drop column). Do NOT autogenerate blindly — write it explicitly.

### 2. Repository methods

In `app/db/repositories.py`, `ReminderRepository`:
- Add `list_due(self, now: datetime, limit: int = 20) -> Sequence[Reminder]`:
  ```python
  stmt = (
      select(Reminder)
      .where(and_(
          Reminder.status == "pending",
          Reminder.reminder_at <= now,
          Reminder.delivered_at.is_(None),
      ))
      .order_by(Reminder.reminder_at.asc())
      .limit(limit)
  )
  ```
- Add `mark_delivered(self, reminder_id: uuid.UUID, delivered_at: datetime) -> Optional[Reminder]` that sets `delivered_at` (and leaves `status = "pending"` so Mark Done / Cancel still work after delivery). Use the same update pattern as `mark_done`.

### 3. Summary card

In `app/presentation/reminder_summary_cards.py`, add `build_reminder_due_card(reminder, job=None) -> Card` (reuse the existing `Card`/`Section` structures from `app/presentation/cards.py`). Content:
- Title: `⏰ Reminder` (or similar).
- The reminder `task`.
- If `job` is present: company, role, status, last_contacted_at, next_action — a short case summary so the user has context.
- Optionally attach the existing reminder action buttons (Mark Done / Cancel) via `build_reminder_keyboard(reminder_id)` so the user can act from the pushed message.
- Never leak internal fields; keep it clean English.

### 4. The worker

Create `app/workers/reminder_delivery.py`:

```python
class ReminderDeliveryWorker:
    def __init__(self, session_factory, bot, allowed_chat_resolver, config):
        # bot: aiogram Bot instance (from telegram_app.bot)
        # allowed_chat_resolver: maps a reminder -> the chat_id to send to
        ...

    async def run_forever(self):
        while not self._stopped:
            try:
                await self.tick()
            except Exception:
                logger.warning("Reminder delivery tick failed safely.")
            await asyncio.sleep(self.interval_seconds)

    async def tick(self):
        now = datetime.now(timezone.utc)
        async with self.session_factory() as session:
            due = await ReminderRepository(session).list_due(now, limit=self.batch_size)
        for reminder in due:
            await self._deliver_one(reminder)

    async def _deliver_one(self, reminder):
        # 1. load linked job (if reminder.job_id) for the summary
        # 2. resolve chat_id (see note below)
        # 3. build_reminder_due_card(reminder, job)
        # 4. send via bot (bot.send_message / TelegramDelivery)
        # 5. on success: mark_delivered(reminder.id, now) in its own session+commit
        # Wrap each reminder in try/except so one bad send never blocks the rest.
```

Rules:
- **Idempotency:** only `list_due` returns not-yet-delivered reminders; `mark_delivered` is set only after a successful send. If send fails, `delivered_at` stays null and it retries next tick. If the process crashes between send and mark, worst case is one duplicate — acceptable, but prefer marking delivered immediately after the send returns 200.
- **Chat resolution:** `Reminder` has no `chat_id`/`user_id` column today. Options, pick one and document it:
  - (a) Store `chat_id` in `reminder.metadata_json` at creation time (update `CreateReminderTool` to persist it), and read it here. **Preferred** — do this: add `chat_id` and `user_id` to the reminder metadata when created.
  - (b) If metadata is absent (legacy rows), fall back to the single allowed user from `config.allowed_telegram_user_ids[0]`.
- **Timezone:** compare in UTC. `reminder_at` is stored timezone-aware.
- **One poller rule:** this worker only calls `bot.send_message`; it must NOT call `start_polling`.

### 5. Wire into main.py

Inside the `async with get_checkpoint_saver()` block, after `telegram_app`/`delivery` are created and before/around `await telegram_app.start_polling()`, start the worker concurrently:

```python
worker = ReminderDeliveryWorker(session_factory, telegram_app.bot, ..., config)
worker_task = asyncio.create_task(worker.run_forever())
try:
    await telegram_app.start_polling()
finally:
    worker.stop()
    worker_task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await worker_task
```

Ensure clean shutdown: on SIGTERM the worker stops, the task is cancelled, engine disposed. Guard the whole worker behind `config.reminder_worker_enabled` (default True, but flaggable).

### 6. Config + env

In `app/config.py` add:
- `reminder_worker_enabled: bool` (env `REMINDER_WORKER_ENABLED`, default `true`)
- `reminder_worker_interval_seconds: int` (env `REMINDER_WORKER_INTERVAL_SECONDS`, default `60`)
- `reminder_worker_batch_size: int` (env `REMINDER_WORKER_BATCH_SIZE`, default `20`)

Document all three in `.env.example`, `docs/RUNTIME_CONFIGURATION.md`, and `docs/PRODUCTION_RUNBOOK.md` (including that it does not start a second poller and how to disable it).

## Acceptance Criteria

- Creating a reminder due in the past (via `CreateReminderTool` in a test) and running one `tick()` sends exactly one message and sets `delivered_at`.
- A second `tick()` sends nothing for the same reminder (idempotent).
- A reminder with a `job_id` includes the job summary in the message.
- A reminder whose `reminder_at` is in the future is not sent.
- If the send raises, `delivered_at` stays null and the next tick retries.
- One failing reminder does not stop delivery of others in the same batch.
- Worker starts with the app and stops cleanly on shutdown; no second poller appears (`pgrep` shows one `app.main`).
- `scripts/secret_scan.py` passes; no secrets in logs.

## Tests Required

`tests/workers/test_reminder_delivery.py` (file-backed SQLite, fake bot):
- `test_due_reminder_is_delivered_once_and_marked`
- `test_future_reminder_not_delivered`
- `test_delivery_is_idempotent_across_ticks`
- `test_reminder_with_job_includes_summary`
- `test_send_failure_leaves_undelivered_for_retry`
- `test_one_failure_does_not_block_batch`

Use a fake bot object recording `send_message` calls; do not hit real Telegram.

## Rollback

Set `REMINDER_WORKER_ENABLED=false` and restart `jobhunter-ai-v3.service`. The migration is additive (nullable column) and safe to leave in place; `downgrade()` drops the column if truly needed.

## Handoff Update Required

Before stopping, update `sprints/sprint_18_intelligent_agent_and_proactive_delivery/STATUS.md` and `HANDOFF.md`, and `docs/DECISIONS.md` if any choice deviated from D-18-002.

## Prompt To Use

```text
Read README_INDEX.md, 00_START_HERE.md, docs/ARCHITECTURE_LOCK.md (v2),
sprints/sprint_18_intelligent_agent_and_proactive_delivery/GOAL.md, REFERENCES.md,
and this task file. Read the official scheduling + aiogram + Alembic docs in REFERENCES.md
and record what you used. Implement ONLY TASK 001. Do not touch the agent/graph.
Do not start a second poller. Run the tests + secret scan + debug checks. Update STATUS and HANDOFF.
```
