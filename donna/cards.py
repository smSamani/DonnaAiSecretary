"""Bot-owned message presentation: send + ledger, edit in place with a single fallback,
approval-card lifecycle (one active card per approval, stale buttons disabled).

Only messages recorded as outbound by this bot are ever edited here; user messages are never
edited or deleted by this module (it has no delete path at all)."""
from __future__ import annotations
import asyncio
import logging
from .store import TelegramStore
from .transport import Keyboard, NotModified, Transport, TransportError
from .types import Scope
from .ui import MAX_CARD_TEXT, SAFE_TEXT, approval_keyboard

log = logging.getLogger('donna.cards')

STATUS_SUFFIX = {
    'applied': '✅ Change saved.',
    'rejected': '⛔ Cancelled. No change.',
    'expired': '⌛ Approval expired.',
    'conflict': '⚠️ The record changed. Please look it up again.',
    'confirming': '⚠️ A second confirmation is required.',
}


def fit(text: str, limit: int = SAFE_TEXT) -> str:
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'


class CardPresenter:
    def __init__(self, transport: Transport, store: TelegramStore, service):
        self.transport, self.store, self.service = transport, store, service

    async def send(self, s: Scope, chat_id: int, text: str, *, kind: str, reply_to: int | None = None,
                   keyboard: Keyboard | None = None, ref_kind: str | None = None, ref_id: str | None = None) -> int:
        """Send and ledger. The ledger row carries the explicit reply linkage for the new message."""
        mid = await self.transport.send_message(chat_id, fit(text), reply_to=reply_to, keyboard=keyboard)
        try:
            await asyncio.to_thread(self.store.record_message, s, mid, 'out', kind, reply_to=reply_to, ref_kind=ref_kind, ref_id=ref_id)
        except Exception as e:
            log.warning('Could not ledger outbound message (%s)', type(e).__name__)
        return mid

    async def edit_in_place(self, s: Scope, chat_id: int, message_id: int, text: str, keyboard: Keyboard | None = None,
                            *, fallback_text: str | None = None) -> str:
        """Edit a bot-owned message. 'edited' on success (including 'not modified'). If the edit is
        unavailable and fallback_text is given, send exactly ONE new status message (replying to the
        card) and return 'fallback'; otherwise 'failed'. Never retries."""
        try:
            await self.transport.edit_message(chat_id, message_id, fit(text), keyboard)
            return 'edited'
        except NotModified:
            return 'edited'
        except TransportError as e:
            log.info('Edit unavailable (%s)', type(e).__name__)
        if fallback_text is None:
            return 'failed'
        try:
            await self.send(s, chat_id, fallback_text, kind='status', reply_to=message_id)
            return 'fallback'
        except TransportError:
            return 'failed'

    # ---- approval cards -------------------------------------------------------------------
    async def present_approval(self, s: Scope, chat_id: int, proposal: dict, *, confirm: bool = False,
                               resend: bool = False) -> int | None:
        """Show an approval card. Exactly one ACTIVE card per approval: if one exists the call is a
        no-op (no duplicate cards after retries); with resend=True (the /pending command) a fresh card
        is sent at the bottom and the older one is superseded (buttons removed, text kept)."""
        pid = str(proposal['id'])
        text = self.service.card(proposal)
        if len(text) > MAX_CARD_TEXT:  # approval payloads are never truncated
            await self.send(s, chat_id, 'The proposed action is too long to safely review. Please narrow your request.', kind='notice')
            return None
        active = await asyncio.to_thread(self.store.cards_for, s, 'approval', pid, True)
        if active and not resend:
            return None
        mid = await self.send(s, chat_id, text, kind='approval_card', keyboard=approval_keyboard(pid, confirm), ref_kind='approval', ref_id=pid)
        for old in active:
            if await asyncio.to_thread(self.store.update_message, s, old['message_id'], status='superseded', expect_revision=old['revision']):
                await self.edit_in_place(s, chat_id, int(old['message_id']), text + '\n\n↓ Moved to a newer message below.', None)
        return mid

    async def settle_approval(self, s: Scope, chat_id: int, pid: str, clicked_message_id: int, text: str,
                              keyboard: Keyboard | None, *, final: bool, fallback_text: str) -> str:
        """Update the approval card(s) in place after a decision; returns 'edited' | 'fallback' | 'failed' | 'noop'.
        Each active card is claimed with a compare-and-swap on its ledger revision, so concurrent or
        repeated clicks edit it once; a click on an already resolved card changes nothing."""
        cards = await asyncio.to_thread(self.store.cards_for, s, 'approval', pid)
        if not cards:  # card sent before the ledger existed: adopt the clicked message
            await asyncio.to_thread(self.store.record_message, s, clicked_message_id, 'out', 'approval_card', ref_kind='approval', ref_id=pid)
            cards = await asyncio.to_thread(self.store.cards_for, s, 'approval', pid)
        targets = [c for c in cards if c['status'] == 'active']
        result = 'noop'
        for card in targets:
            rev = await asyncio.to_thread(self.store.update_message, s, card['message_id'],
                                          status='resolved' if final else 'active', expect_revision=card['revision'])
            if rev is None:
                continue  # another click is already updating this card
            # fallback status message only for the card the user is looking at
            fb = fallback_text if int(card['message_id']) == int(clicked_message_id) else None
            r = await self.edit_in_place(s, chat_id, int(card['message_id']), text, keyboard, fallback_text=fb)
            if result in ('noop', 'failed') or r == 'edited':
                result = r
        return result
