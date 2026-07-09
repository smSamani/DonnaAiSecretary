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
from datetime import datetime, timezone
from typing import Callable, Optional

from app.db.repositories import ReminderRepository, JobRepository
from app.presentation.reminder_summary_cards import build_reminder_due_card

logger = logging.getLogger(__name__)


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
        """Deliver one batch of due reminders. Returns how many were delivered."""
        now = datetime.now(timezone.utc)
        async with self.session_factory() as session:
            due = await ReminderRepository(session).list_due(now, limit=self.batch_size)

        delivered = 0
        for reminder in due:
            try:
                if await self._deliver_one(reminder):
                    delivered += 1
            except Exception:
                # One bad reminder must never block the rest of the batch.
                logger.warning("Failed to deliver one reminder safely; will retry next tick.")
        return delivered

    async def _deliver_one(self, reminder) -> bool:
        chat_id = self.chat_resolver(reminder)
        if not chat_id:
            logger.warning("No chat_id resolved for a due reminder; skipping (not marking delivered).")
            return False

        job = None
        job_id = getattr(reminder, "job_id", None)
        if job_id is not None:
            async with self.session_factory() as session:
                job = await JobRepository(session).get_job(job_id)

        card = build_reminder_due_card(reminder, job, tz_name=self.tz_name)
        text, markup = self._render(card)

        kwargs = {}
        if markup is not None:
            kwargs["reply_markup"] = markup

        # Send directly via the bot so a failure raises and we do NOT mark delivered.
        await self.bot.send_message(chat_id=int(chat_id), text=text, **kwargs)

        # Success -> stamp delivered_at exactly once, in its own committed transaction.
        async with self.session_factory() as session:
            async with session.begin():
                await ReminderRepository(session).mark_delivered(
                    reminder.id, datetime.now(timezone.utc)
                )
        return True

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
