"""Database-free tests for the Telegram interaction layer: callback grammar, choice validation,
text splitting, debounce batcher, bounded policies, startup gate and reminder planning.
All data synthetic; nothing touches the network."""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4
import pytest
from donna.batching import ChatBatcher, Item
from donna.choices import ChoiceOption, ClarificationRequest, resolve_options, selection_turn
from donna.config import Settings, parse_allowed_ids, telegram_startup_problems
from donna.notice_store import plan
from donna.policy import BatchPolicy, ReminderPolicy
from donna.transport import Button, Keyboard
from donna.ui import approval_keyboard, choice_keyboard, parse_callback, reminder_card, reminder_keyboard, split_text

NOW = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)


# ---------- callback grammar and Telegram limits ----------
def test_callback_data_is_opaque_bounded_and_strictly_parsed():
    pid, rid = str(uuid4()), str(uuid4())
    for data in (approval_keyboard(pid).rows[0][0].data, approval_keyboard(pid, True).rows[0][0].data,
                 approval_keyboard(pid).rows[0][1].data, *[b.data for b in reminder_keyboard(rid, 10).rows[0]]):
        assert 1 <= len(data.encode()) <= 64
    assert parse_callback(f'a:{pid}').kind == 'approval' and parse_callback(f'd:{pid}').verb == 'd'
    assert parse_callback(f'n:s:{rid}').ref == rid and parse_callback('c:abcDEF_-0123').kind == 'choice'
    for bad in (None, '', 'a:not-a-uuid', f'x:{pid}', f'a:{pid.upper()}', 'c:', 'c:' + 'x' * 30, f'n:z:{rid}', 'a:' + pid + 'x', 5):
        assert parse_callback(bad) is None


def test_button_rejects_oversize_or_empty_callback_data():
    with pytest.raises(ValueError):
        Button('x', 'a' * 65)
    with pytest.raises(ValueError):
        Button('x', '')
    with pytest.raises(ValueError):
        Button(' ', 'ok')
    assert Button('x', 'é' * 32).data  # 64 bytes exactly (2 bytes each) is allowed
    with pytest.raises(ValueError):
        Button('x', 'é' * 33)


def test_choice_keyboard_uses_only_short_tokens_one_option_per_row():
    kb = choice_keyboard([{'token': 'tok%09d' % i, 'label': f'Option {i}', 'kind': 'choice'} for i in range(3)])
    assert [len(r) for r in kb.rows] == [1, 1, 1] and all(r[0].data.startswith('c:') for r in kb.rows)


def test_split_text_is_bounded_and_marks_shortening():
    assert split_text('') == [] and split_text('short') == ['short']
    text = '\n\n'.join('p%d ' % i + 'x' * 900 for i in range(12))
    parts = split_text(text, limit=4000, max_parts=4)
    assert 1 < len(parts) <= 4 and all(len(p) <= 4000 for p in parts)
    assert not parts[-1].endswith('(shortened)')  # 12*~905 chars fits in 4 parts of 4000
    huge = split_text('word ' * 20000, limit=4000, max_parts=4)
    assert len(huge) == 4 and all(len(p) <= 4000 for p in huge) and huge[-1].endswith('(shortened)')
    assert [len(p) for p in split_text('y' * 9000, limit=4000)] == [4000, 4000, 1000]


# ---------- typed clarification choices ----------
def req(kind, options=(), **kw):
    return ClarificationRequest(question='Which one?', kind=kind, options=list(options), **kw)


def test_choice_request_bounds_by_kind():
    opts = lambda n: [ChoiceOption(label=f'Choice {i}') for i in range(n)]
    for n in (0, 1, 6):
        with pytest.raises(ValueError):
            req('option', opts(n))
    assert len(req('option', opts(2)).options) == 2 and len(req('option', opts(5)).options) == 5
    with pytest.raises(ValueError):
        req('yes_no', opts(2))               # the server renders Yes/No itself
    assert req('yes_no').options == []
    with pytest.raises(ValueError):
        req('option', [ChoiceOption(label='Same'), ChoiceOption(label=' same ')])  # labels must be distinguishable
    with pytest.raises(ValueError):
        req('option', [ChoiceOption(label='A', case_id=uuid4()), ChoiceOption(label='B')])
    with pytest.raises(ValueError):
        req('candidate', [ChoiceOption(case_id=uuid4()), ChoiceOption(value='x')])
    cid = uuid4()
    with pytest.raises(ValueError):
        req('candidate', [ChoiceOption(case_id=cid), ChoiceOption(case_id=cid)])
    with pytest.raises(ValueError):
        req('date_time', [ChoiceOption(label='no value'), ChoiceOption(value=NOW.isoformat())])
    with pytest.raises(ValueError):
        ClarificationRequest.model_validate({'question': 'Which one?', 'kind': 'yes_no', 'callback_data': 'x'})  # no extra fields


def lookup_from(cases):
    return lambda cid: cases.get(cid)


def test_resolution_is_deterministic_and_server_labelled():
    a, b = str(uuid4()), str(uuid4())
    cases = {a: {'id': a, 'company': 'ACME', 'role': 'Data Analyst', 'status': 'interview', 'created_at': '2030-01-01'},
             b: {'id': b, 'company': 'ACME', 'role': 'Engineer', 'status': 'tracked', 'created_at': '2030-01-02'}}
    r = req('candidate', [ChoiceOption(case_id=a), ChoiceOption(case_id=b)])
    out = resolve_options(r, tz='UTC', now=NOW, case_lookup=lookup_from(cases))
    assert [o.label for o in out] == ['ACME – Data Analyst (interview)', 'ACME – Engineer (tracked)']
    assert [o.case_id for o in out] == [a, b]
    # unknown or foreign case ids are refused: the lookup is the scoped store
    with pytest.raises(ValueError):
        resolve_options(req('candidate', [ChoiceOption(case_id=a), ChoiceOption(case_id=uuid4())]), tz='UTC', now=NOW, case_lookup=lookup_from(cases))
    # identical label -> disambiguated by creation date
    cases[b] = cases[a] | {'id': b, 'created_at': '2030-01-05'}
    out = resolve_options(r, tz='UTC', now=NOW, case_lookup=lookup_from(cases))
    assert len({o.label for o in out}) == 2 and 'created 2030' not in out[0].label and '2030-01-05' in out[1].label


def test_date_time_options_are_future_tz_aware_and_labelled_in_user_timezone():
    good = [ChoiceOption(value='2030-01-02T09:00:00+00:00'), ChoiceOption(value='2030-01-02T15:30:00+03:00')]
    out = resolve_options(req('date_time', good), tz='Europe/Istanbul', now=NOW, case_lookup=lambda c: None)
    assert [o.label for o in out] == ['Wed 02 Jan, 12:00', 'Wed 02 Jan, 15:30']
    assert out[0].value == '2030-01-02T09:00:00+00:00'
    for bad in ('2030-01-02T09:00:00', '2029-01-02T09:00:00+00:00', 'tomorrow'):
        with pytest.raises(ValueError):
            resolve_options(req('date_time', [ChoiceOption(value=bad), ChoiceOption(value='2030-02-01T09:00:00+00:00')]), tz='UTC', now=NOW, case_lookup=lambda c: None)


def test_yes_no_and_option_rendering_and_selection_turn():
    yn = resolve_options(req('yes_no'), tz='UTC', now=NOW, case_lookup=lambda c: None)
    assert [(o.label, o.value) for o in yn] == [('Yes', 'yes'), ('No', 'no')]
    opts = resolve_options(req('option', [ChoiceOption(label='  Call\n me  '), ChoiceOption(label='x' * 100)]), tz='UTC', now=NOW, case_lookup=lambda c: None)
    assert opts[0].label == 'Call me' and len(opts[1].label) <= 48
    turn = selection_turn('Which one?', 'date_time', 'Wed 02 Jan, 12:00', '2030-01-02T09:00:00+00:00', None)
    assert turn.startswith('[Button answer]') and 'Selected date/time: 2030-01-02T09:00:00+00:00' in turn


# ---------- debounce batcher: order, anchors, bounds ----------
async def collect(policy, script):
    groups = []
    b = ChatBatcher(policy, groups.append)
    for delay, item in script:
        if delay:
            await asyncio.sleep(delay)
        b.add(item)
    await asyncio.sleep(policy.debounce_s * 4 + 0.05)
    b.close()
    return groups


def it(mid, text='hi', reply_to=None, user=1):
    return Item(1, user, mid, text, reply_to)


async def test_burst_merges_in_order_with_last_message_as_anchor():
    groups = await collect(BatchPolicy(debounce_s=0.03, max_wait_s=1), [(0, it(11, 'a')), (0.005, it(12, 'b')), (0.005, it(13, 'c'))])
    assert len(groups) == 1 and groups[0].text == 'a\nb\nc' and groups[0].anchor == 13 and groups[0].reply_to is None


async def test_out_of_order_arrival_is_sorted_by_message_id():
    groups = await collect(BatchPolicy(debounce_s=0.03, max_wait_s=1), [(0, it(12, 'second')), (0, it(11, 'first'))])
    assert groups[0].text == 'first\nsecond' and groups[0].anchor == 12


async def test_different_reply_threads_and_commands_never_merge():
    script = [(0, it(1, 'a')), (0, it(2, 'b', reply_to=500)), (0, it(3, 'c', reply_to=500)), (0, it(4, 'd', reply_to=501)),
              (0, it(5, '/pending')), (0, it(6, 'e')), (0, it(7, 'f'))]
    groups = await collect(BatchPolicy(debounce_s=0.03, max_wait_s=1), script)
    assert [(g.text, g.reply_to, g.anchor) for g in groups] == [
        ('a', None, 1), ('b\nc', 500, 3), ('d', 501, 4), ('/pending', None, 5), ('e\nf', None, 7)]
    assert groups[3].is_command and not groups[0].is_command


async def test_different_users_never_merge():
    groups = await collect(BatchPolicy(debounce_s=0.03, max_wait_s=1), [(0, it(1, 'a', user=1)), (0, it(2, 'b', user=2))])
    assert len(groups) == 2


async def test_group_bounds_items_and_chars():
    groups = await collect(BatchPolicy(debounce_s=0.05, max_wait_s=5, max_items=3, max_chars=1000), [(0, it(i, 'x')) for i in range(1, 8)])
    assert [len(g.items) for g in groups] == [3, 3, 1]
    groups = await collect(BatchPolicy(debounce_s=0.05, max_wait_s=5, max_items=9, max_chars=1000), [(0, it(1, 'a' * 600)), (0, it(2, 'b' * 600))])
    assert [len(g.items) for g in groups] == [1, 1]  # would exceed max_chars together


async def test_max_wait_bounds_a_steady_trickle():
    policy = BatchPolicy(debounce_s=0.06, max_wait_s=0.15)
    script = [(0 if i == 0 else 0.03, it(i + 1, str(i))) for i in range(12)]  # a message every 30 ms for ~0.36 s
    groups = await collect(policy, script)
    assert len(groups) >= 2 and [i.message_id for g in groups for i in g.items] == list(range(1, 13))


async def test_zero_debounce_disables_batching():
    groups = await collect(BatchPolicy(debounce_s=0, max_wait_s=0), [(0, it(1)), (0, it(2))])
    assert [len(g.items) for g in groups] == [1, 1]


# ---------- bounded policies ----------
def test_policies_clamp_operator_values():
    bad = SimpleNamespace(donna_reminder_repeat_seconds=1, donna_reminder_max_repeats=10_000, donna_reminder_max_attempts=0,
                          donna_reminder_snooze_minutes=-5, donna_debounce_seconds='nonsense', donna_batch_max_chars=10**9,
                          donna_reply_anchor_mode='whatever')
    rp, bp = ReminderPolicy.from_settings(bad), BatchPolicy.from_settings(bad)
    assert rp.repeat_seconds == 30 and rp.max_repeats == 10 and rp.max_attempts == 1 and rp.snooze_minutes == 1
    assert rp.total_notifications == 11 and rp.retry_delay_seconds <= rp.repeat_seconds
    assert bp.debounce_s == 1.2 and bp.max_chars == 7500 and bp.reply_mode == 'auto'
    d = ReminderPolicy.from_settings(SimpleNamespace())
    assert (d.repeat_seconds, d.max_repeats, d.escalate_from) == (120, 3, 2)  # documented defaults
    with pytest.raises(ValueError):
        ReminderPolicy(repeat_seconds=0)


# ---------- Gemini-only credential gate ----------
def settings_ns(**kw):
    base = dict(donna_enable_live_api=True, donna_enable_telegram=True, telegram_bot_token='synthetic-token', telegram_user_ids='42',
                donna_provider='gemini', gemini_api_key='synthetic', openai_api_key='', donna_embedding_provider='gemini', donna_enable_voice=False)
    return SimpleNamespace(**(base | kw))


def test_gemini_only_setup_does_not_require_an_openai_key():
    assert telegram_startup_problems(settings_ns()) == []
    assert telegram_startup_problems(settings_ns(donna_embedding_provider='none')) == []


def test_gate_requires_only_what_enabled_components_need():
    assert any('OPENAI_API_KEY' in p and 'DONNA_PROVIDER' in p for p in telegram_startup_problems(settings_ns(donna_provider='openai')))
    assert any('DONNA_EMBEDDING_PROVIDER=openai' in p for p in telegram_startup_problems(settings_ns(donna_embedding_provider='openai')))
    assert any('VOICE' in p for p in telegram_startup_problems(settings_ns(donna_enable_voice=True)))
    assert telegram_startup_problems(settings_ns(donna_enable_voice=True, openai_api_key='synthetic')) == []
    assert any('GEMINI_API_KEY' in p for p in telegram_startup_problems(settings_ns(gemini_api_key='')))
    problems = telegram_startup_problems(settings_ns(telegram_bot_token='', telegram_user_ids='', donna_enable_telegram=False))
    assert len(problems) == 3 and not any('synthetic' in p for p in problems)
    assert any('integers' in p for p in telegram_startup_problems(settings_ns(telegram_user_ids='abc')))
    assert parse_allowed_ids(' 1, 2 ,,3') == {1, 2, 3}


def test_real_settings_defaults_are_safe_and_bounded():
    s = Settings(_env_file=None, database_url='postgresql://synthetic/none', openai_api_key='', gemini_api_key='')
    assert s.donna_enable_live_api is False and s.donna_enable_telegram is False  # opt-in stays opt-in
    assert s.donna_reminder_repeat_seconds == 120 and s.donna_enable_choices is True
    assert telegram_startup_problems(s)  # nothing enabled by default


# ---------- reminder escalation plan (pure policy table) ----------
def notice(**kw):
    base = dict(state='scheduled', intent=None, sent_count=0, attempts=0, next_at=None, snoozed_until=None, lease_until=None,
                rstatus='pending', due=NOW - timedelta(seconds=1), message_id=None)
    return base | kw


def test_escalation_plan_table():
    p = ReminderPolicy(repeat_seconds=120, max_repeats=3, escalate_from=2)
    assert plan(notice(), p, NOW) == 'first'
    assert plan(notice(due=NOW + timedelta(seconds=5)), p, NOW) is None                      # not due yet
    n = lambda **kw: notice(state='notified', next_at=NOW - timedelta(seconds=1), message_id=7, **kw)
    assert plan(n(sent_count=1), p, NOW) == 'quiet'                                           # repeat 1 < escalate_from
    assert plan(n(sent_count=2), p, NOW) == 'alert'                                           # repeat 2 alerts
    assert plan(n(sent_count=3), p, NOW) == 'alert'
    assert plan(n(sent_count=4), p, NOW) == 'finalize'                                        # 1 + 3 sent: stop sending
    assert plan(notice(state='notified', sent_count=1, next_at=NOW + timedelta(seconds=1)), p, NOW) is None
    assert plan(n(sent_count=2, attempts=1, intent='quiet'), p, NOW) == 'quiet'               # a retry replays the planned action
    assert plan(n(sent_count=1, lease_until=NOW + timedelta(seconds=30)), p, NOW) is None     # leased by another worker
    assert plan(n(sent_count=1, lease_until=NOW - timedelta(seconds=1)), p, NOW) == 'quiet'   # lease expired: crash recovery
    for st in ('acknowledged', 'exhausted', 'failed', 'closed'):
        assert plan(notice(state=st, next_at=NOW - timedelta(seconds=1)), p, NOW) is None     # terminal / answered: never repeats
    assert plan(notice(state='snoozed', snoozed_until=NOW + timedelta(seconds=60)), p, NOW) is None
    assert plan(notice(state='snoozed', snoozed_until=NOW - timedelta(seconds=1)), p, NOW) == 'first'
    assert plan(n(sent_count=1, rstatus='completed'), p, NOW) == 'cleanup'
    assert plan(notice(state='failed', rstatus='cancelled'), p, NOW) is None
    # policy extremes: escalate_from=1 alerts on every repeat, a huge value never alerts
    assert plan(n(sent_count=1), ReminderPolicy(escalate_from=1), NOW) == 'alert'
    assert plan(n(sent_count=3), ReminderPolicy(escalate_from=99), NOW) == 'quiet'
    assert plan(notice(state='notified', sent_count=1, next_at=NOW - timedelta(seconds=1)), ReminderPolicy(max_repeats=0), NOW) == 'finalize'


def test_reminder_card_is_a_pure_function_of_state():
    rid = uuid4()
    view = dict(reminder_id=rid, task='Call recruiter', company='ACME', role='Data Analyst', due=NOW, state='notified', sent_count=2,
                snoozed_until=None, ack_action=None, rstatus='pending')
    text, kb = reminder_card(view, 'Europe/Istanbul', 4, 10)
    assert 'Call recruiter' in text and 'ACME – Data Analyst' in text and '2030-01-01 15:00' in text and 'Reminder 2 of 4' in text
    assert [b.text for b in kb.rows[0]] == ['✅ Done', '😴 Snooze 10m', '🔕 Dismiss'] and all(str(rid) in b.data for b in kb.rows[0])
    for state, needle in (('acknowledged', 'Dismissed'), ('snoozed', 'Snoozed until'), ('exhausted', 'No answer'), ('scheduled', 'Rescheduled')):
        t, k = reminder_card(view | {'state': state, 'snoozed_until': NOW, 'ack_action': 'dismiss'}, 'UTC', 4, 10)
        assert needle in t and (k is not None) == (state == 'exhausted')
    assert 'Completed' in reminder_card(view | {'state': 'closed', 'rstatus': 'completed'}, 'UTC', 4, 10)[0]
    assert reminder_card(view | {'state': 'closed', 'rstatus': 'cancelled'}, 'UTC', 4, 10)[1] is None
