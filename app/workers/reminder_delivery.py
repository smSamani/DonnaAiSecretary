"""Proactive reminder delivery worker.

Wakes up on an interval, finds reminders that are due and not yet delivered, and
pushes a Telegram message (task + optional case summary + action buttons) using the
EXISTING bot instance. It NEVER starts a second update poller — it only sends.

Delivery is idempotent: `ReminderRepository.list_due` returns only reminders whose
`delivered_at` is NULL, and `mark_delivered` is stamped only after a successful send.
If a send fails, `delivered_at` stays NULL and the reminder is retried on the next tick.
"""
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Callable, Optional

from app.db.repositories import ReminderRepository, JobRepository
from app.presentation.reminder_summary_cards import build_reminder_due_card

logger = logging.getLogger(__name__)

# Escalation ladder for a reminder that is delivered but never marked done:
#   deliver → (NUDGE_AFTER) nudge → (FINAL_AFTER) final re-ask → stop.
NUDGE_AFTER = timedelta(minutes=2)
FINAL_AFTER = timedelta(minutes=30)


class ReminderDeliveryWorker:
    def __init__(
        self,
        session_factory,
        bot,
        config,
        delivery=None,
        chat_resolver: Optional[Callable] = None,
    ):
        """
        session_factory: async_sessionmaker producing AsyncSession.
        bot: aiogram Bot instance (telegram_app.bot). Used only to send.
        config: app Config (reads worker interval/batch + allowed user fallback + timezone).
        delivery: optional TelegramDelivery — reused only for its pure card formatting/markup
                  helpers. Sends go directly through `bot` so send failures propagate to us.
        chat_resolver: reminder -> chat_id (str). Defaults to metadata_json chat_id, then the
                       first allowed Telegram user id.
        """
        self.session_factory = session_factory
        self.bot = bot
        self.config = config
        self.interval_seconds = max(1, int(getattr(config, "reminder_worker_interval_seconds", 60)))
        self.batch_size = max(1, int(getattr(config, "reminder_worker_batch_size", 20)))
        self.tz_name = getattr(config, "app_timezone", "Europe/London") or "Europe/London"
        self.chat_resolver = chat_resolver or self._default_chat_resolver
        self._stopped = False

        if delivery is not None:
            self._delivery = delivery
        else:
            # Build a delivery only for its formatting helpers; guard if aiogram is absent.
            try:
                from app.transport.telegram_delivery import TelegramDelivery
                self._delivery = TelegramDelivery(bot)
            except Exception:
                self._delivery = None

    def stop(self) -> None:
        self._stopped = True

    def _default_chat_resolver(self, reminder) -> Optional[str]:
        # Preferred: chat_id persisted in the reminder metadata at creation time.
        metadata = getattr(reminder, "metadata_json", None) or {}
        chat_id = metadata.get("chat_id") if isinstance(metadata, dict) else None
        if chat_id:
            return str(chat_id)
        # Fallback (single-user bot / legacy rows): first allowed Telegram user id.
        allowed = getattr(self.config, "allowed_telegram_user_ids", "") or ""
        first = allowed.split(",")[0].strip() if allowed else ""
        return first or None

    async def run_forever(self) -> None:
        while not self._stopped:
            try:
                await self.tick()
            except Exception:
                logger.warning("Reminder delivery tick failed safely.")
            try:
                await asyncio.sleep(self.interval_seconds)
            except asyncio.CancelledError:
                break

    async def tick(self) -> int:
        """
        Process one batch of active reminders. Returns how many messages were sent.
        Escalation ladder for a reminder that stays pending (not marked done):
          1. deliver at its due time,
          2. a nudge NUDGE_AFTER minutes later,
          3. one final re-ask NUDGE_AFTER + FINAL_AFTER later,
          4. then stop — no more messages.
        Marking done cancels all of this automatically (it leaves the pending set).
        """
        now = datetime.now(timezone.utc)
        async with self.session_factory() as session:
            active = await ReminderRepository(session).list_active(now, limit=self.batch_size)

        sent = 0
        for reminder in active:
            try:
                if await self._process_one(reminder, now):
                    sent += 1
            except Exception:
                # One bad reminder must never block the rest of the batch.
                logger.warning("Reminder escalation step failed safely; will retry next tick.")
        return sent

    async def _process_one(self, reminder, now) -> bool:
        meta = getattr(reminder, "metadata_json", None) or {}
        stage = int(meta.get("esc_stage", 0))
        delivered_at = self._aware(getattr(reminder, "delivered_at", None))
        reminder_at = self._aware(getattr(reminder, "reminder_at", None))

        # 1) First delivery.
        if delivered_at is None:
            if reminder_at is not None and reminder_at <= now:
                if await self._send(reminder, intro=None):
                    await self._save_stage(reminder.id, stage=0, last_at=now, delivered_at=now)
                    return True
            return False

        last_at = self._parse(meta.get("esc_last_at")) or delivered_at

        # 2) Nudge, NUDGE_AFTER after delivery.
        if stage == 0 and now >= last_at + NUDGE_AFTER:
            if await self._send(reminder, intro="👋 Quick nudge — this is still on your list:"):
                await self._save_stage(reminder.id, stage=1, last_at=now)
                return True
            return False

        # 3) Final re-ask, FINAL_AFTER after the nudge.
        if stage == 1 and now >= last_at + FINAL_AFTER:
            if await self._send(reminder, intro="⏰ Last reminder on this one — I'll leave it with you after this:"):
                await self._save_stage(reminder.id, stage=2, last_at=now)
                return True
            return False

        # stage >= 2 → escalation finished; stay silent.
        return False

    async def _send(self, reminder, intro=None) -> bool:
        chat_id = self.chat_resolver(reminder)
        if not chat_id:
            logger.warning("No chat_id resolved for a reminder; skipping.")
            return False

        job = None
        job_id = getattr(reminder, "job_id", None)
        if job_id is not None:
            async with self.session_factory() as session:
                job = await JobRepository(session).get_job(job_id)

        card = build_reminder_due_card(reminder, job, tz_name=self.tz_name)
        text, markup = self._render(card)
        if intro:
            text = f"{intro}\n\n{text}"

        kwargs = {}
        if markup is not None:
            kwargs["reply_markup"] = markup
        # Send directly so a failure raises and we do NOT advance the stage.
        await self.bot.send_message(chat_id=int(chat_id), text=text, **kwargs)
        return True

    async def _save_stage(self, reminder_id, *, stage, last_at, delivered_at=None) -> None:
        async with self.session_factory() as session:
            async with session.begin():
                await ReminderRepository(session).set_escalation(
                    reminder_id, stage=stage, last_at=last_at, delivered_at=delivered_at
                )

    @staticmethod
    def _aware(dt):
        if dt is None:
            return None
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    @staticmethod
    def _parse(value):
        if not value:
            return None
        try:
            dt = datetime.fromisoformat(str(value))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            return None

    def _render(self, card):
        """Return (text, markup) reusing TelegramDelivery's pure helpers when available."""
        if self._delivery is not None:
            text = self._delivery._format_card(card)
            markup = self._delivery._build_markup(card.buttons)
            return text, markup
        # Minimal fallback formatting if delivery/aiogram is unavailable.
        lines = [card.title or ""]
        for sec in card.sections:
            if sec.title:
                lines.append(sec.title)
            if sec.content:
                lines.append(sec.content)
        if card.footer:
            lines.append(card.footer)
        return "\n".join(l for l in lines if l).strip(), None
