"""Transport-neutral Telegram interaction controller.

Inbound text  -> durable dedupe -> per-chat debounce batcher -> per-chat FIFO queue -> one worker
                 per chat (serial) -> Service.respond -> deterministic delivery.
Inbound button -> answered promptly -> routed by callback grammar:
                 approval (a/d/r), clarification choice (c:token), reminder notice (n:d|s|x:id).

The model never sees or sets Telegram message ids, reply parameters, callback data or tokens; those
live in the ledger (TelegramStore) and are produced by this module and `ui`.
"""
from __future__ import annotations
import asyncio
import logging
import time
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import datetime
from .batching import ChatBatcher, Group, Item
from .cards import STATUS_SUFFIX, CardPresenter, fit
from .choices import clean, selection_turn
from .notice_store import NoticeStore
from .policy import BatchPolicy, ReminderPolicy
from .repository import Conflict
from .store import TelegramStore
from .task_store import TaskStore
from .transport import Transport, TransportError
from .types import Action, Scope
from .ui import (SAFE_TEXT, approval_keyboard, choice_keyboard, local_time, parse_callback, reminder_card, split_text)

log = logging.getLogger('donna.controller')

HELP = ('Send a job description, an update, a follow-up question or a reminder. Every case change requires your approval.\n'
        '/pending: show open approvals and unfinished reminder tasks\n/reminders: show pending reminders and whether you answered them')
TOASTS = {'applied': 'Saved', 'rejected': 'Cancelled', 'expired': 'Approval expired', 'conflict': 'The record changed',
          'confirming': 'A second confirmation is required.'}
REMINDER_KINDS = {'complete_reminder', 'cancel_reminder', 'reschedule_reminder'}


@dataclass(frozen=True)
class InboundMessage:
    chat_id: int
    user_id: int
    chat_type: str
    message_id: int
    text: str
    reply_to: int | None = None
    update_id: int | None = None


@dataclass(frozen=True)
class InboundCallback:
    callback_id: str
    user_id: int
    chat_id: int
    chat_type: str
    message_id: int
    data: str | None
    update_id: int | None = None


@dataclass(frozen=True)
class ChoiceTurn:
    chat_id: int
    user_id: int
    callback_id: str
    card_message_id: int
    text: str


class _Chat:
    def __init__(self, batcher: ChatBatcher):
        self.batcher = batcher
        self.queue: deque = deque()
        self.worker: asyncio.Task | None = None


class _Answer:
    """Answers a callback query at most once and never raises."""

    def __init__(self, transport: Transport, callback_id: str):
        self.transport, self.callback_id, self.done = transport, callback_id, False

    async def send(self, text: str | None = None, alert: bool = False):
        if self.done:
            return
        self.done = True
        try:
            await self.transport.answer_callback(self.callback_id, text, alert)
        except TransportError:
            pass


class Controller:
    def __init__(self, service, store: TelegramStore, notices: NoticeStore, transport: Transport, *, allowed: set[int],
                 batch: BatchPolicy | None = None, reminder: ReminderPolicy | None = None, timezone: str = 'UTC',
                 notifier=None, clock=time.monotonic):
        self.service, self.store, self.notices, self.transport = service, store, notices, transport
        self.allowed, self.batch, self.reminder, self.timezone = set(allowed), batch or BatchPolicy(), reminder or ReminderPolicy(), timezone
        self.notifier, self.clock = notifier, clock
        self.cards = CardPresenter(transport, store, service)
        self._chats: dict[int, _Chat] = {}
        self._seen: OrderedDict = OrderedDict()
        self._bg: set[asyncio.Task] = set()

    # ---- plumbing -------------------------------------------------------------------------
    def _scope(self, user_id: int, chat_id: int, chat_type: str) -> Scope | None:
        if chat_type != 'private' or user_id not in self.allowed:
            return None
        return Scope(owner=str(user_id), chat=str(chat_id))

    def is_authorised(self, user_id: int, chat_type: str) -> bool:
        return chat_type == 'private' and user_id in self.allowed

    def _dup(self, key) -> bool:
        """In-memory, synchronous first line of dedupe (the durable claim is the authority)."""
        if key in self._seen:
            return True
        self._seen[key] = None
        if len(self._seen) > 4096:
            self._seen.popitem(last=False)
        return False

    def _chat(self, chat_id: int) -> _Chat:
        st = self._chats.get(chat_id)
        if st is None:
            st = self._chats[chat_id] = _Chat(ChatBatcher(self.batch, lambda g, c=chat_id: self._enqueue(c, g), self.clock))
        return st

    def _enqueue(self, chat_id: int, item) -> None:
        st = self._chat(chat_id)
        st.queue.append(item)
        if st.worker is None or st.worker.done():
            st.worker = asyncio.get_running_loop().create_task(self._drain(chat_id))

    def _spawn(self, coro) -> None:
        t = asyncio.get_running_loop().create_task(coro)
        self._bg.add(t)
        t.add_done_callback(self._bg.discard)

    async def _drain(self, chat_id: int) -> None:
        """The single worker of a chat: items are handled strictly one at a time, in queue order."""
        st = self._chats[chat_id]
        while st.queue:
            item = st.queue.popleft()
            try:
                if isinstance(item, Group):
                    await self._process_group(item)
                else:
                    await self._process_choice(item)
            except Exception as e:
                log.warning('Turn failed (%s)', type(e).__name__)
                try:
                    await self.transport.send_message(chat_id, 'Sorry, something went wrong with that message. Nothing was changed.')
                except TransportError:
                    pass

    async def wait_idle(self, flush: bool = False, timeout: float = 15.0) -> None:
        """Until no open batch, queued work, worker or background task remains. flush=True closes open
        batches immediately instead of waiting for their debounce (tests, shutdown)."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            busy = False
            for st in self._chats.values():
                if st.batcher.open is not None:
                    if flush:
                        st.batcher.close()
                    busy = True
                if st.queue or (st.worker is not None and not st.worker.done()):
                    busy = True
            if any(not t.done() for t in self._bg):
                busy = True
            if not busy:
                return
            if loop.time() > deadline:
                raise TimeoutError('controller did not become idle')
            await asyncio.sleep(0.005)

    async def shutdown(self) -> None:
        await self.wait_idle(flush=True)

    # ---- inbound text ---------------------------------------------------------------------
    async def on_message(self, m: InboundMessage) -> None:
        s = self._scope(m.user_id, m.chat_id, m.chat_type)
        if s is None:
            return
        key = ('m', m.chat_id, m.message_id)
        if self._dup(key):
            return
        try:
            if not await asyncio.to_thread(self.store.claim_inbound, s, 'message', m.message_id, m.update_id):
                return  # redelivered update: already seen durably
            await asyncio.to_thread(self.store.record_message, s, m.message_id, 'in',
                                    'command' if m.text.startswith('/') else 'text', reply_to=m.reply_to, raw_text=m.text)
        except Exception:
            self._seen.pop(key, None)
            raise
        self._chat(m.chat_id).batcher.add(Item(m.chat_id, m.user_id, m.message_id, m.text, m.reply_to, m.update_id))

    async def _process_group(self, g: Group) -> None:
        first = g.items[0]
        chat_id = first.chat_id
        s = Scope(owner=str(first.user_id), chat=str(chat_id))
        try:
            await asyncio.to_thread(self.store.bind_input_group, s, str(g.anchor), [i.message_id for i in g.items])
            if g.is_command and await self._command(s, chat_id, first):
                return
            await self._turn(s, chat_id, g.text, request_id=str(g.anchor), reply_to=g.reply_to, anchor=g.anchor,
                             force_anchor=len(g.items) > 1 or g.reply_to is not None, consume_text_answer=not g.is_command)
        finally:
            for i in g.items:
                try:
                    await asyncio.to_thread(self.store.finish_inbound, s, 'message', i.message_id)
                except Exception as e:
                    log.warning('Could not mark inbound processed (%s)', type(e).__name__)

    async def _command(self, s: Scope, chat_id: int, item: Item) -> bool:
        """Known slash commands answer immediately and are never quote-replied. Unknown commands fall
        through to the model as an ordinary single-message turn."""
        cmd = item.text.split()[0].split('@')[0].lower()
        if cmd in ('/start', '/help'):
            await self.cards.send(s, chat_id, HELP, kind='reply')
            return True
        if cmd == '/pending':
            props = await asyncio.to_thread(self.service.repo.pending, s)
            drafts = await asyncio.to_thread(TaskStore(self.service.repo).open_tasks, s, str(item.message_id))
            if drafts:
                lines = ['Waiting for clarification:']
                for draft in drafts:
                    day = f" ({draft['local_date']}, {draft['zone']})" if draft['local_date'] else ''
                    lines.append(f"• {draft['task']}{day} — {draft['question']}")
                for part in split_text('\n'.join(lines)):
                    await self.cards.send(s, chat_id, part, kind='reply', ref_kind='task_turn',
                                          ref_id=str(item.message_id))
            if not props and not drafts:
                await self.cards.send(s, chat_id, 'No pending approvals.', kind='reply')
            for p in reversed(props):  # oldest first, newest at the bottom
                await self.cards.present_approval(s, chat_id, p, confirm=p.get('status') == 'confirming', resend=True)
            return True
        if cmd == '/reminders':
            await self.cards.send(s, chat_id, await self._reminder_list(s), kind='reply')
            return True
        return False

    async def _reminder_list(self, s: Scope) -> str:
        rows = await asyncio.to_thread(self.notices.listing, s)
        if not rows:
            return 'No pending reminders.'
        now = datetime.now().astimezone()
        lines = ['Pending reminders:']
        for r in rows:
            st = r['notice_state']
            if st in (None, 'scheduled'):
                label = 'due, not sent yet' if datetime.fromisoformat(r['due']) <= now else 'upcoming'
            else:
                label = {'notified': f"reminded {r['sent_count']}x, waiting for you", 'snoozed': 'snoozed',
                         'acknowledged': 'you answered it', 'exhausted': 'no answer after all reminders',
                         'failed': 'delivery failed', 'closed': 'closed'}.get(st, st)
            case = f" ({r['company']})" if r.get('company') else ''
            lines.append(f"• {r['task']}{case}: {local_time(r['due'], self.timezone)} [{label}]")
        return '\n'.join(lines)

    async def _typing(self, chat_id: int) -> None:
        try:
            await self.transport.send_typing(chat_id)
        except TransportError:
            pass

    async def _turn(self, s: Scope, chat_id: int, text: str, *, request_id: str, reply_to: int | None, anchor: int | None,
                    force_anchor: bool, consume_text_answer: bool) -> None:
        await self._typing(chat_id)
        answered = None
        if consume_text_answer:
            answered = await asyncio.to_thread(self.store.take_text_answer, s, reply_to)
            if answered:
                text = f'[Typed answer to your button question]\nQuestion: "{clean(answered["prompt"], 400)}"\nAnswer: {text}'
        context_anchor = reply_to or (answered and answered.get('message_id'))
        outcome = await self.service.respond(s, request_id, text, str(context_anchor) if context_anchor else None)
        if answered and answered.get('message_id'):
            await self.cards.edit_in_place(s, chat_id, int(answered['message_id']),
                                           f"{answered.get('card_text') or answered['prompt']}\n\n✍️ Answered in your own words.", None)
            await asyncio.to_thread(self.store.update_message, s, int(answered['message_id']), status='resolved')
        await self._deliver(s, chat_id, outcome, anchor, force_anchor)

    async def _anchor(self, s: Scope, anchor: int | None, force: bool) -> int | None:
        """Which input (if any) this answer is quote-replied to. Always one of the inputs of THIS turn
        (the last one of a batch), never an unrelated earlier message. Policy 'auto' quotes only when it
        disambiguates: a burst, a user reply thread, or newer messages having arrived since the anchor.
        A lone message answered right away is not quoted."""
        if anchor is None:
            return None
        if force or self.batch.reply_mode == 'always':
            return anchor
        newest = await asyncio.to_thread(self.store.max_message_id, s)
        return anchor if newest > anchor else None

    async def _deliver(self, s: Scope, chat_id: int, outcome, anchor: int | None, force_anchor: bool) -> None:
        for pid in outcome.retired_approvals:
            cards = await asyncio.to_thread(self.store.cards_for, s, 'approval', pid, True)
            if cards:
                await self.cards.settle_approval(s, chat_id, pid, cards[0]['message_id'],
                                                 'Withdrawn after your change.', None, final=True,
                                                 fallback_text='Previous approval withdrawn.')
        for old in outcome.retired_questions:
            await self._disable_question_card(s, chat_id, old, 'This task has been updated.')
        text = (outcome.text or '').strip()
        q = outcome.question
        if not text and not q:
            text = 'Please review the proposed action.' if outcome.proposals else 'I have nothing to add. Could you rephrase?'
        reply_to = await self._anchor(s, anchor, force_anchor)
        card_text = None
        if q:
            merged = (text + '\n\n' if text else '') + q['prompt']
            if len(merged) <= SAFE_TEXT:
                card_text, text = merged, ''  # one message: model text + deterministic question
            else:
                card_text = q['prompt']
        first = True
        for part in split_text(text):
            mid = await self.cards.send(s, chat_id, part, kind='reply', reply_to=reply_to if first else None,
                                        ref_kind='task_turn' if outcome.task_request else None, ref_id=outcome.task_request)
            if first:
                try:  # lets a later quote-reply to this message find its case
                    await asyncio.to_thread(self.service.repo.record_turn, s, str(mid), 'assistant', text, outcome.case_id)
                except Exception as e:
                    log.warning('Could not record reply turn (%s)', type(e).__name__)
            first = False
        for p in outcome.proposals:
            if p.get('status') == 'pending':
                await self.cards.present_approval(s, chat_id, p)
        if q:
            mid = await self.cards.send(s, chat_id, card_text, kind='question_card', reply_to=reply_to if first else None,
                                        keyboard=choice_keyboard(q['options']), ref_kind='question', ref_id=q['id'])
            await asyncio.to_thread(self.store.bind_question, s, q['id'], mid, card_text)
            for old in q.get('superseded', []):
                await self._disable_question_card(s, chat_id, old, '↓ Replaced by a newer question.')

    async def _disable_question_card(self, s: Scope, chat_id: int, q: dict, note: str) -> None:
        if not q.get('message_id'):
            return
        await self.cards.edit_in_place(s, chat_id, int(q['message_id']), f"{q.get('card_text') or q.get('prompt') or ''}\n\n{note}", None)
        await asyncio.to_thread(self.store.update_message, s, int(q['message_id']), status='superseded')

    # ---- callbacks ------------------------------------------------------------------------
    async def on_callback(self, cb: InboundCallback) -> None:
        s = self._scope(cb.user_id, cb.chat_id, cb.chat_type)
        ans = _Answer(self.transport, cb.callback_id)
        try:
            if s is None:
                await ans.send('Not authorised', alert=True)
                return
            if self._dup(('c', cb.callback_id)):
                return
            parsed = parse_callback(cb.data)
            if parsed is None:
                await ans.send('This button is no longer valid.', alert=True)
                return
            if not await asyncio.to_thread(self.store.claim_inbound, s, 'callback', cb.callback_id, cb.update_id):
                return
            try:
                if parsed.kind == 'approval':
                    await self._on_approval(s, cb, parsed, ans)
                elif parsed.kind == 'choice':
                    await self._on_choice(s, cb, parsed, ans)
                else:
                    await self._on_notice(s, cb, parsed, ans)
            finally:
                try:
                    await asyncio.to_thread(self.store.finish_inbound, s, 'callback', cb.callback_id)
                except Exception:
                    pass
        except Exception as e:
            log.warning('Callback failed (%s)', type(e).__name__)
            await ans.send('Something went wrong. Please try again.', alert=True)
        finally:
            await ans.send()  # always stop the client spinner, once

    # approvals
    async def _on_approval(self, s: Scope, cb: InboundCallback, parsed, ans: _Answer) -> None:
        pid = parsed.ref
        try:
            result = await self.service.decide(s, pid, parsed.verb != 'r', parsed.verb == 'd', serialize=False)
        except (ValueError, Conflict):
            await ans.send('Approval unavailable', alert=True)
            return
        status = result['status']
        await ans.send(TOASTS.get(status, status))  # promptly, before any message edit
        proposal = await asyncio.to_thread(self.service.repo.get_approval, s, pid)
        if proposal is None:
            return
        suffix = STATUS_SUFFIX.get(status, status)
        text = fit(self.service.card(proposal) + '\n\n' + suffix, SAFE_TEXT)
        await self.cards.settle_approval(s, cb.chat_id, pid, cb.message_id, text,
                                         approval_keyboard(pid, True) if status == 'confirming' else None,
                                         final=status != 'confirming', fallback_text=suffix)
        if status == 'applied':
            self._spawn(self.service.index(s))
            rid = (proposal['action'] or {}).get('reminder_id')
            if rid and proposal['action'].get('kind') in REMINDER_KINDS and self.notifier is not None:
                await self.notifier.on_reminder_changed(s, rid)

    # clarification choices
    async def _on_choice(self, s: Scope, cb: InboundCallback, parsed, ans: _Answer) -> None:
        res = await asyncio.to_thread(self.store.select_choice, s, parsed.ref, cb.message_id)
        st = res['status']
        if st in ('unknown', 'foreign'):
            await ans.send('This button is not available.', alert=True)  # no detail: do not reveal foreign tokens
            return
        if st == 'replayed':
            await ans.send('Already answered.')
            return
        if st in ('stale', 'expired'):
            await ans.send('This question is no longer active.' if st == 'stale' else 'This question has expired.', alert=True)
            # Only an expired card still shows live buttons. A stale tap (answered / superseded / wrong card)
            # must not overwrite what the card already says, e.g. the user's selection.
            if st == 'expired' and res.get('message_id') == cb.message_id:
                await self.cards.edit_in_place(s, cb.chat_id, cb.message_id,
                                               f"{res.get('card_text') or res['prompt']}\n\n⌛ No longer active.", None)
                await asyncio.to_thread(self.store.update_message, s, cb.message_id, status='resolved')
            return
        base = res.get('card_text') or res['prompt']
        if res['kind'] == 'free_text':
            await ans.send('Type your answer in the chat.')
            note = '✍️ Waiting for your answer: type it in the chat.'
        else:
            await ans.send('Selected: ' + res['label'])
            note = f"✅ {res['label']}"
        # Disable the buttons by editing the card in place; one fallback status message at most.
        await self.cards.edit_in_place(s, cb.chat_id, cb.message_id, f'{base}\n\n{note}', None, fallback_text=note)
        if res['kind'] != 'free_text':
            text = selection_turn(res['prompt'], res['qkind'], res['label'], res['value'], res['case_id'])
            chat = self._chat(cb.chat_id)
            chat.batcher.close()  # keep order: anything typed before the tap is handled first
            self._enqueue(cb.chat_id, ChoiceTurn(cb.chat_id, cb.user_id, cb.callback_id, cb.message_id, text))

    async def _process_choice(self, t: ChoiceTurn) -> None:
        s = Scope(owner=str(t.user_id), chat=str(t.chat_id))
        await self._turn(s, t.chat_id, t.text, request_id='cb:' + t.callback_id, reply_to=t.card_message_id,
                         anchor=t.card_message_id, force_anchor=False, consume_text_answer=False)

    # reminder notices
    async def _on_notice(self, s: Scope, cb: InboundCallback, parsed, ans: _Answer) -> None:
        action = {'d': 'done', 's': 'snooze', 'x': 'dismiss'}[parsed.verb]
        res = await asyncio.to_thread(self.notices.ack, s, parsed.ref, action, self.reminder)
        st = res['status']
        if st == 'unknown':
            await ans.send('Reminder not found.', alert=True)
            return
        view = res.get('view')
        if st in ('already', 'closed', 'inactive', 'snooze_limit'):
            await ans.send({'already': 'Already handled.', 'closed': 'This reminder is no longer pending.',
                            'inactive': 'This reminder card is out of date.',
                            'snooze_limit': 'Snooze limit reached. Choose Done or Dismiss.'}[st], alert=st != 'already')
            if st == 'closed' and view is not None:  # strip the dead buttons from the card the user tapped
                text, kb = reminder_card(view | {'state': 'closed'}, self.timezone, self.reminder.total_notifications, self.reminder.snooze_minutes)
                await self.cards.edit_in_place(s, cb.chat_id, cb.message_id, text, kb)
            return
        await ans.send({'done': 'Completed.', 'snooze': f'Snoozed for {self.reminder.snooze_minutes} min.',
                        'dismiss': 'Dismissed.'}[action])
        text, kb = reminder_card(view, self.timezone, self.reminder.total_notifications, self.reminder.snooze_minutes)
        live = int(view['message_id']) if view.get('message_id') else None
        await self.cards.edit_in_place(s, cb.chat_id, cb.message_id, text, kb, fallback_text=text.splitlines()[-1])
        if live is not None and live != cb.message_id:
            await self.cards.edit_in_place(s, cb.chat_id, live, text, kb)
    # ---- maintenance ----------------------------------------------------------------------
    async def sweep(self, now: datetime | None = None) -> int:
        """Expire overdue questions and disable their buttons (silent, in-place)."""
        rows = await asyncio.to_thread(self.store.sweep_expired_questions, now)
        for r in rows:
            s = Scope(owner=r['owner'], chat=r['chat'])
            await self._disable_question_card(s, int(r['chat']), r, '⌛ This question expired.')
        return len(rows)
