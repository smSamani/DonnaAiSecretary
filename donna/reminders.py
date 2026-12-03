"""Reminder delivery: one visible card per reminder, bounded repeats, edit-in-place when quiet,
replacement when the repeat must actually alert. See NoticeStore for the state machine and
ReminderPolicy / notice_store.plan for the escalation rules.

Safety properties implemented here:
- results are recorded with a fenced compare-and-swap (a click or another worker wins races);
- when an alerting repeat needs a NEW message, the replacement is recorded first and only then is the
  previous own reminder card retired (delete, else one attempt to strip its buttons). Each of those is
  attempted exactly once, so a failing delete cannot loop or spam;
- only messages the bot recorded as its own transient reminder cards are ever deleted; user messages,
  approval cards and audit rows are never touched;
- at most 1+max_repeats notifications are ever sent per cycle, failures are capped by max_attempts.
"""
from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone
from .notice_store import NoticeStore
from .policy import ReminderPolicy
from .store import TelegramStore
from .transport import (EditUnavailable, Forbidden, NotModified, RetryAfter, Transport, TransportError)
from .types import Scope
from .ui import reminder_card

log = logging.getLogger('donna.reminders')


def utcnow():
    return datetime.now(timezone.utc)


class ReminderNotifier:
    def __init__(self, notices: NoticeStore, store: TelegramStore, transport: Transport, policy: ReminderPolicy,
                 timezone: str = 'UTC', owners: list[str] | None = None):
        self.notices, self.store, self.transport, self.policy, self.tz, self.owners = notices, store, transport, policy, timezone, owners

    # ---- rendering ------------------------------------------------------------------------
    def card(self, view: dict):
        return reminder_card(view, self.tz, self.policy.total_notifications, self.policy.snooze_minutes)

    @staticmethod
    def _projected(row: dict) -> dict:
        """The view as it will be once this delivery succeeds."""
        return dict(row) | {'state': 'notified', 'sent_count': 1 if row['action'] == 'first' else row['sent_count'] + 1}

    # ---- driver ---------------------------------------------------------------------------
    async def tick(self, now: datetime | None = None) -> int:
        """One pass: claim due work and handle each row independently (one failure never blocks the rest)."""
        now = now or utcnow()
        rows = await asyncio.to_thread(self.notices.claim, self.policy, now, 5, self.owners)
        for row in rows:
            await self._handle(row, now)
        return len(rows)

    async def _handle(self, row: dict, now: datetime):
        s = Scope(owner=row['owner'], chat=row['chat'])
        chat_id, action = int(row['chat']), row['action']
        try:
            if action in ('first', 'alert'):
                await self._send_new(s, chat_id, row, now)
            elif action == 'quiet':
                await self._quiet_repeat(s, chat_id, row, now)
            elif action == 'finalize':
                if await asyncio.to_thread(self.notices.settle, row, 'exhausted', now):
                    await self.reconcile(s, await asyncio.to_thread(self.notices.view, s, str(row['reminder_id'])))
            elif action == 'cleanup':
                if await asyncio.to_thread(self.notices.settle, row, 'closed', now):
                    await self.reconcile(s, await asyncio.to_thread(self.notices.view, s, str(row['reminder_id'])))
        except Forbidden as e:
            await self._failed(row, now, permanent=True, error=type(e).__name__)
        except RetryAfter as e:
            await self._failed(row, now, retry_after=e.seconds, error='RetryAfter')
        except TransportError as e:
            await self._failed(row, now, error=type(e).__name__)
        except Exception as e:  # DB or programming error: bounded retry, never a hot loop
            log.warning('Reminder handling failed (%s)', type(e).__name__)
            await self._failed(row, now, error=type(e).__name__)

    async def _failed(self, row, now, *, permanent=False, retry_after=None, error=''):
        try:
            state = await asyncio.to_thread(self.notices.fail_send, row, now=now, policy=self.policy,
                                            permanent=permanent, retry_after=retry_after, error=error)
            if state == 'failed':
                log.warning('Reminder delivery gave up (%s)', error)
        except Exception as e:
            log.warning('Could not record reminder failure (%s); lease expiry will retry', type(e).__name__)

    # ---- actions --------------------------------------------------------------------------
    async def _send_new(self, s: Scope, chat_id: int, row: dict, now: datetime):
        text, kb = self.card(self._projected(row))
        new_id = await self.transport.send_message(chat_id, text, keyboard=kb)
        try:  # record the replacement before anything else is removed
            await asyncio.to_thread(self.store.record_message, s, new_id, 'out', 'reminder', ref_kind='reminder', ref_id=str(row['reminder_id']))
        except Exception as e:
            log.warning('Could not ledger reminder card (%s)', type(e).__name__)
        if not await asyncio.to_thread(self.notices.complete_send, row, message_id=new_id, now=now, policy=self.policy):
            # Lost a race (the user clicked, or another worker advanced the row). Our card is unmanaged:
            # remove it once and make the live card show the truth.
            await self._retire(s, chat_id, new_id)
            await self.reconcile(s, await asyncio.to_thread(self.notices.view, s, str(row['reminder_id'])))
            return
        old = row.get('message_id')
        if old and int(old) != int(new_id):
            await self._retire(s, chat_id, int(old))

    async def _quiet_repeat(self, s: Scope, chat_id: int, row: dict, now: datetime):
        old = row.get('message_id')
        if not old:
            return await self._send_new(s, chat_id, row, now)
        text, kb = self.card(self._projected(row))
        try:
            await self.transport.edit_message(chat_id, int(old), text, kb)
        except NotModified:
            pass
        except EditUnavailable:
            return await self._send_new(s, chat_id, row, now)  # the card is gone or uneditable: replace it
        if await asyncio.to_thread(self.notices.complete_send, row, message_id=int(old), now=now, policy=self.policy):
            await asyncio.to_thread(self.store.update_message, s, int(old))
        else:
            await self.reconcile(s, await asyncio.to_thread(self.notices.view, s, str(row['reminder_id'])))

    async def _retire(self, s: Scope, chat_id: int, message_id: int):
        """Remove a previous OWN reminder card, once. Never raises, never retries."""
        info = await asyncio.to_thread(self.store.get_message, s, message_id)
        if not info or info['direction'] != 'out' or info['kind'] != 'reminder':
            return  # not provably our transient reminder card: leave it alone
        status = 'deleted'
        try:
            await self.transport.delete_message(chat_id, message_id)
        except TransportError:
            status = 'delete_failed'  # e.g. outside the deletion window; try to at least disable its buttons, once
            try:
                await self.transport.edit_message(chat_id, message_id, '⏰ (replaced by a newer reminder below)', None)
            except TransportError:
                pass
        try:
            await asyncio.to_thread(self.store.update_message, s, message_id, status=status)
        except Exception as e:
            log.warning('Could not ledger card retirement (%s)', type(e).__name__)

    # ---- reconciliation -------------------------------------------------------------------
    async def reconcile(self, s: Scope, view: dict | None):
        """Make the live card show the current state (silent edit, best effort, no fallback message)."""
        if not view or not view.get('message_id'):
            return
        text, kb = self.card(view)
        try:
            await self.transport.edit_message(int(s.chat), int(view['message_id']), text, kb)
        except TransportError:
            pass

    async def on_reminder_changed(self, s: Scope, reminder_id: str):
        """Call after an approved complete/cancel/reschedule so the card reflects it immediately."""
        view = await asyncio.to_thread(self.notices.close_if_not_pending, s, reminder_id)
        await self.reconcile(s, view)
