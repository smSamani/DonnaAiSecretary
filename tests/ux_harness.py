"""Shared harness for the Telegram UX tests: a World wires the real controller, store, notice store,
notifier and Service to a real Postgres database and the in-memory fake transport. No network."""
from __future__ import annotations
import asyncio
import itertools
import json
import random
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4
from agents.models.interface import Model, ModelResponse
from agents.tool_context import ToolContext
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText
from fake_telegram import FakeTransport
from donna.controller import Controller, InboundCallback, InboundMessage
from donna.notice_store import NoticeStore
from donna.outcome import Outcome
from donna.policy import BatchPolicy, ReminderPolicy
from donna.reminders import ReminderNotifier
from donna.service import Service
from donna.store import TelegramStore
from donna.types import Action, Application, Scope

_ids = itertools.count(random.randrange(10**8, 10**11))
_upd = itertools.count(random.randrange(10**6, 10**9))

# Generous relative to real database round-trips (each inbound message costs a few connections), so
# a rapid burst in a test is never split by timing. Tests that do not exercise the debounce call
# settle() (flush=True), which closes open batches at once.
FAST_BATCH = BatchPolicy(debounce_s=0.3, max_wait_s=3.0)
POLICY = ReminderPolicy(repeat_seconds=120, max_repeats=3, escalate_from=2, max_attempts=3, retry_delay_seconds=30,
                        snooze_minutes=10, max_snoozes=2, lease_seconds=60)


class FakeRuntime:
    """Stands in for the model: records every turn and returns a scripted Outcome (default: an echo)."""

    def __init__(self, handler=None):
        self.calls: list = []
        self.active = self.max_active = 0
        self.handler = handler

    async def reply_ex(self, s, request_id, text, reply_to=None):
        call = SimpleNamespace(scope=s, request_id=request_id, text=text, reply_to=reply_to)
        self.calls.append(call)
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            await asyncio.sleep(0.01)
            if self.handler:
                out = self.handler(call)
                if asyncio.iscoroutine(out):
                    out = await out
                if out is not None:
                    return out
            return Outcome(f'echo: {text}')
        finally:
            self.active -= 1


class World:
    def __init__(self, repo, runtime=None, *, batch=None, reminder=None):
        self.repo = repo
        self.user = next(_ids)
        self.chat = self.user          # private chat: chat id == user id
        self.other = next(_ids)        # a second ALLOWED user (wrong-scope tests)
        self.stranger = next(_ids)     # not on the allowlist
        self.scope = Scope(owner=str(self.user), chat=str(self.chat))
        self.t = FakeTransport()
        self.store, self.notices = TelegramStore(repo), NoticeStore(repo)
        self.runtime = runtime or FakeRuntime()
        self.service = Service(repo, None, self.runtime, 'UTC')
        self.policy = reminder or POLICY
        self.notifier = ReminderNotifier(self.notices, self.store, self.t, self.policy, 'UTC')
        self.batch = batch or FAST_BATCH
        self.ctl = self.controller()

    def controller(self):
        return Controller(self.service, self.store, self.notices, self.t, allowed={self.user, self.other}, batch=self.batch,
                          reminder=self.policy, timezone='UTC', notifier=self.notifier)

    async def say(self, text, reply_to=None, *, as_user=None, mid=None, update_id=None):
        uid = as_user or self.user
        mid = mid or self.t.user_message_id()
        await self.ctl.on_message(InboundMessage(uid, uid, 'private', mid, text, reply_to, update_id or next(_upd)))
        return mid

    async def click(self, message_id, data, *, as_user=None, callback_id=None):
        uid = as_user or self.user
        cid = callback_id or f'cb{next(_upd)}'
        await self.ctl.on_callback(InboundCallback(cid, uid, uid, 'private', message_id, data, next(_upd)))
        return cid

    async def settle(self, flush=True):
        await self.ctl.wait_idle(flush=flush)

    def rows(self, sql, *args):
        with self.repo.conn() as c:
            return c.execute(sql, args).fetchall()

    def ledger(self, message_id):
        return self.store.get_message(self.scope, message_id)

    def last_answer(self):
        return self.t.answers[-1]


def fresh_update_id():
    return next(_upd)


def make_case(repo, s, company='Co', role='Analyst'):
    p = repo.stage(s, str(uuid4()), Action(kind='create_case', application=Application(company=company, role=role)))
    return repo.decision(s, p['id'], True)['result']['case_id']


def stage(repo, s, action):
    return repo.stage(s, str(uuid4()), action) | {'action': action.payload()}


def make_reminder(w, task='Call recruiter', company='Remco', role='Analyst'):
    """A real pending reminder (via the normal staged+approved path). Returns (reminder_id, due)."""
    cid = make_case(w.repo, w.scope, company, role)
    due = datetime.now(timezone.utc) + timedelta(minutes=1)
    p = w.repo.stage(w.scope, str(uuid4()), Action(kind='create_reminder', case_id=cid, task=task, due=due))
    return w.repo.decision(w.scope, p['id'], True)['result']['reminder_id'], due


def assert_only_bot_messages_touched(w):
    """User messages are never edited or deleted: every edit/delete targets a bot-sent message."""
    for c in w.t.calls:
        if c[0] in ('edit', 'delete'):
            assert (c[1], c[2]) in w.t.bot_ids, f'{c[0]} targeted a message the bot did not send'


# ---- scripted SDK model (for the real AgentRuntime) ----
class Scripted(Model):
    def __init__(self, items, usage=None, *, scripted_intake=False):
        self.items = iter(items)
        self.usage = usage or Usage()
        self.inputs: list = []
        self.scripted_intake = scripted_intake

    async def get_response(self, *a, **k):
        # Existing case/chat scripts begin after the mandatory semantic routing step.
        if not self.scripted_intake and k['model_settings'].tool_choice == 'interpret_turn':
            return ModelResponse(output=[call('interpret_turn', {'plan': {'route': 'other'}})], usage=self.usage, response_id=None)
        self.inputs.append(k.get('input', a[1] if len(a) > 1 else None))
        return ModelResponse(output=[next(self.items)], usage=self.usage, response_id=None)

    async def stream_response(self, *a, **k):
        raise AssertionError('not used')
        yield


def call(name, args):
    return ResponseFunctionToolCall(type='function_call', name=name, call_id='call_' + uuid4().hex[:8], arguments=json.dumps(args))


def say(text):
    return ResponseOutputMessage(id='msg_' + uuid4().hex[:8], type='message', role='assistant', status='completed',
                                 content=[ResponseOutputText(type='output_text', text=text, annotations=[])])


def rt_settings(**kw):
    d = dict(donna_model='unused', donna_max_output_tokens=600, donna_max_turns=8, donna_timezone='UTC', donna_api_daily_budget_usd=1e9,
             donna_input_price_per_mtok=.10, donna_output_price_per_mtok=.50, donna_active_case_ttl_minutes=30,
             donna_enable_choices=True, donna_choice_ttl_minutes=15)
    return SimpleNamespace(**(d | kw))


def tool_ctx(ctx, name):
    return ToolContext(context=ctx, tool_name=name, tool_call_id='call', tool_arguments='')
