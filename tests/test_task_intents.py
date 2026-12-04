"""Actual SDK tool calls, runtime entry points and disposable repository rows; synthetic text only."""
import json
import os
from datetime import date, datetime, time, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from donna.agent import AgentRuntime
from donna.repository import Conflict
from donna.retrieval import Retriever
from donna.task_intents import TaskChange, TurnPlan, reconcile_slots
from donna.task_store import TaskStore
from donna.types import Scope
from fake_telegram import buttons
from ux_harness import Scripted, World, call, rt_settings, say

U1 = ("farda bayad beram kharid ina noon begiram o moz proteghal\n"
      "ru Interview proposalam ham bayad kaar konm\n"
      "ye zang bayad be Alex bezanm saat 10 sobh")
U2 = "9 miram kharid\nsaat 12 zohr ham miram ro interview kaar konm"
SHOP = 'Buy bread, bananas and oranges'
WORK = 'Work on interview proposal'
CALL = 'Call Alex'
ZONE = 'Europe/Istanbul'


@pytest.fixture
def task_repo(request, tmp_path):
    if os.environ.get('DONNA_TEST_DATABASE_URL'):
        return request.getfixturevalue('repo')  # normal test-local.sh path, with its isolated DB guard
    from task_sqlite import fresh_repository
    return fresh_repository(tmp_path)


def intake(changes=(), **kw):
    return call('interpret_turn', {'plan': dict(route='tasks', changes=list(changes), **kw)})


def first():
    a, b, c = U1.splitlines()
    return intake([
        dict(op='new', task=SHOP, quote=a, days_from_now=1, question='Che saati miri kharid?'),
        dict(op='new', task=WORK, quote=b, days_from_now=1, question='Che saati ro proposal kaar mikoni?'),
        dict(op='new', task=CALL, quote=c, days_from_now=1, clock='10:00'),
    ], language='finglish')


def runtime(task_repo, items, **settings):
    return AgentRuntime(task_repo, Retriever(task_repo, None), rt_settings(donna_timezone=ZONE, **settings),
                        model=Scripted(items, scripted_intake=True))


def records(task_repo, s):
    with task_repo.conn() as c:
        rows = c.execute("SELECT * FROM task_intents WHERE owner=%s AND chat=%s", (s.owner, s.chat)).fetchall()
        return {r['task']: r for r in rows}


def change(row, quote, op='answer', **fields):
    return dict(op=op, id=str(row['id']), target=row['task'], quote=quote, **fields)


def test_slot_arithmetic_anchors_to_source_zone_and_date():
    now = datetime(2034, 2, 3, 23, 30, tzinfo=timezone.utc)
    new = TaskChange(op='new', task='Groceries', quote='فردا خرید', zone='+03:30', days_from_now=1)
    day, _, zone, due, _ = reconcile_slots(new, {}, now, 'UTC')
    assert day == date(2034, 2, 5) and due is None
    reply = TaskChange(op='answer', id=uuid4(), target='Groceries', clock='09:00', quote='نه صبح')
    _, _, _, due, _ = reconcile_slots(reply, dict(local_date=day, zone=zone), now + timedelta(hours=10), 'UTC')
    assert due.isoformat() == '2034-02-05T09:00:00+03:30'
    with pytest.raises(Conflict):
        reconcile_slots(reply.model_copy(update={'day': day + timedelta(days=1)}), dict(local_date=day), now, 'UTC')


@pytest.mark.parametrize('day,clock', [('2030-03-10','02:30'), ('2030-11-03','01:30')])
def test_dst_needs_clarification(day, clock):
    ch = TaskChange(op='new', task='Call', quote='call', day=day, clock=clock, zone='America/New_York')
    _, _, _, due, question = reconcile_slots(ch, {}, datetime(2029, 1, 1, tzinfo=timezone.utc), 'UTC')
    assert due is None and question


def test_semantic_contract_rejects_partial_inventory_and_missing_identity():
    plan = TurnPlan(route='tasks', changes=[TaskChange(op='new', task=CALL, quote=U1.splitlines()[-1], clock='10:00')])
    with pytest.raises(Conflict, match='whole message'):
        plan.check_evidence(U1)
    with pytest.raises(ValidationError):
        TaskChange(op='answer', id=uuid4(), quote='at noon', clock='12:00')
    with pytest.raises(ValidationError):
        TurnPlan(route='tasks', changes=[dict(op='answer', id=(tid := uuid4()), target=WORK, quote='at noon', clock='12:00'),
                                         dict(op='cancel', id=tid, target=WORK, quote='cancel')])


async def test_exact_finglish_two_turns_real_approvals_after_restart(task_repo, scope, monkeypatch):
    # Freeze the inference clock in the future. Move it across midnight before U2.
    # Any implementation that recomputes 'tomorrow' on U2 would create the wrong day.
    from donna import context_builder
    base = datetime.now(ZoneInfo(ZONE)).replace(hour=23, minute=45) + timedelta(days=7)
    class Clock(datetime):
        stamp = base
        @classmethod
        def now(cls, tz=None):
            return cls.stamp.astimezone(tz)
    monkeypatch.setattr(context_builder, 'datetime', Clock)
    rt = runtime(task_repo, [first()])
    one = await rt.reply_ex(scope, 'u1', U1)
    rows = records(task_repo, scope)
    assert set(rows) == {SHOP, WORK, CALL}
    day = base.date() + timedelta(days=1)
    assert all(r['local_date'] == day and r['zone'] == ZONE for r in rows.values())
    assert rows[SHOP]['state'] == rows[WORK]['state'] == 'open'
    assert rows[CALL]['state'] == 'proposed' and rows[CALL]['local_time'] == time(10)
    assert [p['action']['task'] for p in one.proposals] == [CALL]
    assert rows[SHOP]['question'] in one.text and rows[WORK]['question'] in one.text
    assert len(task_repo.pending(scope)) == 1 and task_repo.reminders(scope) == []

    Clock.stamp += timedelta(hours=2)
    a, b = U2.splitlines()
    resumed = runtime(task_repo, [intake([change(rows[SHOP], a, clock='09:00'),
                                     change(rows[WORK], b, clock='12:00')], language='finglish')])
    two = await resumed.reply_ex(scope, 'u2', U2)
    sdk_input = resumed.intake.model.inputs[0]
    payload = json.loads(sdk_input if isinstance(sdk_input, str) else sdk_input[0]['content'])
    offered = {r['task']: r for r in payload['tasks']}
    assert offered[CALL]['state'] == 'proposed' and offered[SHOP]['id'] == str(rows[SHOP]['id'])
    assert offered[WORK]['local_date'] == str(day) and offered[WORK]['missing_slots'] == ['time']
    assert {p['action']['task'] for p in two.proposals} == {SHOP, WORK}
    approvals = task_repo.pending(scope)
    assert len(approvals) == 3
    for p in approvals:
        due = datetime.fromisoformat(p['action']['due'])
        assert due.date() == day and due.utcoffset() == timedelta(hours=3)
        assert due.hour == {SHOP:9, WORK:12, CALL:10}[p['action']['task']]
    assert records(task_repo, scope)[CALL]['version'] == 1 and task_repo.reminders(scope) == []
    for key, msg, ids in [('u1', U1, one.proposals), ('u2', U2, two.proposals)]:
        replay = await runtime(task_repo, []).reply_ex(scope, key, msg)
        assert {p['id'] for p in replay.proposals} == {p['id'] for p in ids}
    assert len(task_repo.pending(scope)) == 3
    for p in approvals:
        assert task_repo.decision(scope, p['id'], True)['status'] == 'applied'
        assert task_repo.decision(scope, p['id'], True)['status'] == 'applied'
    assert {r['task'] for r in task_repo.reminders(scope)} == {SHOP, WORK, CALL}
    assert not (await resumed.reply_ex(scope, 'u2', U2)).proposals
    with task_repo.conn() as c:
        raw = c.execute("SELECT content FROM turns WHERE owner=%s AND role='user' ORDER BY message_id", (scope.owner,)).fetchall()
    assert [r['content'] for r in raw] == [U1, U2]


async def test_ambiguous_partial_persian_answer_unrelated_turn_and_later_reply(task_repo, scope):
    await runtime(task_repo, [first()]).reply_ex(scope, 'one', U1)
    rows = records(task_repo, scope)
    before = rows[CALL]['approval_id']
    msg = 'خرید ساعت ۹\nروی پروپوزال ظهر کار می‌کنم'
    a, b = msg.splitlines()
    out = await runtime(task_repo, [intake([change(rows[SHOP], a, ambiguous_clock='09:00', question='۹ صبح یا شب؟'),
                                       change(rows[WORK], b, clock='12:00')], language='fa')]).reply_ex(scope, 'two', msg)
    assert [p['action']['task'] for p in out.proposals] == [WORK]
    assert '۹ صبح یا شب؟' in out.text and records(task_repo, scope)[SHOP]['local_time'] is None
    offered = TaskStore(task_repo).view(scope, 'peek', 'later', None).for_model()
    shopping = next(r for r in offered if r['task'] == SHOP)
    assert shopping['missing_slots'] == ['meridiem'] and shopping['ambiguous_clock'] == '09:00:00'
    other = runtime(task_repo, [call('interpret_turn', {'plan': {'route':'other'}}), say('Hello!')])
    await other.reply_ex(scope, 'three', 'hello!')
    assert records(task_repo, scope)[SHOP]['version'] == 2
    for i in range(16):
        task_repo.record_turn(scope, f'old-{i}', 'user', 'unrelated background')
    proposal = await runtime(task_repo, [intake([change(rows[SHOP], 'شب', meridiem='pm')])]).reply_ex(scope, 'four', 'شب', 'two')
    assert [p['action']['task'] for p in proposal.proposals] == [SHOP]
    assert records(task_repo, scope)[CALL]['approval_id'] == before
    assert records(task_repo, scope)[SHOP]['local_date'] == rows[SHOP]['local_date']
    assert records(task_repo, scope)[SHOP]['local_time'] == time(21)


async def test_no_text_only_success_or_partial_writes(task_repo, scope):
    wrong = await runtime(task_repo, [say('Three reminders ready!')] * 2).reply_ex(scope, 'bad', U1)
    assert 'ready' not in wrong.text and not wrong.proposals and records(task_repo, scope) == {}
    broken = intake([dict(op='new', task=CALL, quote=U1.splitlines()[2], days_from_now=1, clock='10:00')])
    fixed = await runtime(task_repo, [broken, first()]).reply_ex(scope, 'repair', U1)
    assert [p['action']['task'] for p in fixed.proposals] == [CALL] and len(records(task_repo, scope)) == 3
    rows = records(task_repo, scope)
    a, b = U2.splitlines()
    bad_match = change(rows[CALL], b, clock='12:00')
    for invalid in (bad_match, bad_match | {'id': str(rows[WORK]['id'])}, bad_match | {'id': str(uuid4())}):
        bad = intake([change(rows[SHOP], a, clock='09:00'), invalid])
        out = await runtime(task_repo, [bad, bad]).reply_ex(scope, str(uuid4()), U2)
        assert not out.proposals and 'ready for approval' not in out.text
        assert records(task_repo, scope)[SHOP]['state'] == 'open' and len(task_repo.pending(scope)) == 1


async def test_corrections_cancel_stale_plan_and_scope(task_repo, scope):
    await runtime(task_repo, [first()]).reply_ex(scope, 'one', U1)
    rows = records(task_repo, scope)
    store = TaskStore(task_repo)
    text = 'Actually call at eleven'
    stale = store.view(scope, 'stale', text, None)
    edit = intake([change(rows[CALL], text, op='correct', clock='11:00')])
    out = await runtime(task_repo, [edit]).reply_ex(scope, 'two', text)
    assert len(out.proposals) == 1
    assert task_repo.decision(scope, str(rows[CALL]['approval_id']), True)['status'] == 'rejected'
    assert task_repo.reminders(scope) == []
    plan = TurnPlan(route='tasks', changes=[change(rows[CALL], text, op='correct', clock='14:00')])
    with pytest.raises(Conflict):
        store.apply(scope, 'stale', stale, plan, datetime.now(timezone.utc), ZONE, {})
    msg = 'Drop the phone call and skip the grocery run'
    a, b = 'Drop the phone call', 'and skip the grocery run'
    plan = intake([change(rows[CALL], a, op='cancel'), change(rows[SHOP], b, op='cancel')])
    await runtime(task_repo, [plan]).reply_ex(scope, 'three', msg)
    fresh = records(task_repo, scope)
    assert fresh[CALL]['state'] == fresh[SHOP]['state'] == 'cancelled'
    assert fresh[WORK]['state'] == 'open' and not task_repo.pending(scope)
    for foreign in (Scope(owner='other', chat=scope.chat), Scope(owner=scope.owner, chat='another')):
        assert not store.view(foreign, 'x', 'cancel', None).records
        bad = intake([change(rows[WORK], 'cancel', op='cancel')])
        result = await runtime(task_repo, [bad, bad]).reply_ex(foreign, 'attack', 'cancel')
        assert not result.proposals and records(task_repo, scope)[WORK]['state'] == 'open'


async def test_button_identity_and_individual_raw_messages(task_repo):
    w = World(task_repo)
    when = datetime.now(timezone.utc) + timedelta(days=4)
    slots = [when.replace(hour=h).isoformat() for h in [9, 21]]
    w.service.runtime = runtime(task_repo, [intake([dict(op='new', quote='Go shopping', task=SHOP,
        question='Morning or evening?', choices=slots), dict(op='new', quote='write the brief', task=WORK,
        question='When will you write?')])])
    mid = await w.say('Go shopping')
    mid2 = await w.say('write the brief')
    await w.settle()
    assert w.ledger(mid)['raw_text'] == 'Go shopping' and w.ledger(mid2)['raw_text'] == 'write the brief'
    assert w.ledger(mid)['turn_request'] == str(mid2)
    q = next(c for c in w.t.visible(w.chat) if any(b.data.startswith('c:') for b in buttons(c)))
    w.service.runtime = runtime(task_repo, [])
    await w.click(q.message_id, buttons(q)[0].data)
    await w.settle()
    assert [p['action']['task'] for p in task_repo.pending(w.scope)] == [SHOP]
    assert records(task_repo, w.scope)[WORK]['state'] == 'open'


async def test_reply_to_older_thread_cannot_target_newer_task(task_repo, scope):
    r = task_repo
    await runtime(r, [first()]).reply_ex(scope, 'older', U1)
    msg = 'Tomorrow I also need to return the library books.'
    new = intake([dict(op='new', quote=msg, task='Return books', days_from_now=1)])
    await runtime(r, [new]).reply_ex(scope, 'newer', msg)
    rows = records(r, scope)
    text = 'At a quarter past four in the afternoon'
    wrong = intake([change(rows['Return books'], text, clock='16:15')])
    no = await runtime(r, [wrong, wrong]).reply_ex(scope, 'wrong', text, 'older')
    assert not no.proposals and records(r, scope)['Return books']['state'] == 'open'
    correct = intake([change(rows[WORK], text, clock='16:15')])
    yes = await runtime(r, [correct]).reply_ex(scope, 'ok', text, 'older')
    assert [p['action']['task'] for p in yes.proposals] == [WORK]


async def test_typed_button_reply_preserves_raw_and_handles_two_named_answers(task_repo):
    w = World(task_repo)
    when = datetime.now(timezone.utc) + timedelta(days=5)
    options = [when.replace(hour=h).isoformat() for h in (9, 21)]
    w.service.runtime = runtime(task_repo, [intake([
        dict(op='new', quote='Go shopping', task=SHOP, day=str(when.date()), zone='UTC',
             question='When will you shop?', choices=options),
        dict(op='new', quote='work on the proposal', task=WORK, day=str(when.date()), zone='UTC',
             question='When will you write?')])])
    await w.say('Go shopping, work on the proposal')
    await w.settle()
    q = next(c for c in w.t.visible(w.chat) if buttons(c))
    rows = records(task_repo, w.scope)
    text = 'Groceries at nine in the morning, writing at noon'
    changes = [change(rows[SHOP], 'Groceries at nine in the morning', clock='09:00'),
               change(rows[WORK], 'writing at noon', clock='12:00')]
    w.service.runtime = runtime(task_repo, [intake(changes)])
    answer = await w.say(text, reply_to=q.message_id)
    await w.settle()
    assert {p['action']['task'] for p in task_repo.pending(w.scope)} == {SHOP, WORK}
    assert q.keyboard is None
    with task_repo.conn() as c:
        saved = c.execute("SELECT content FROM turns WHERE owner=%s AND message_id=%s AND role='user'",
                          (w.scope.owner, str(answer))).fetchone()
    assert saved['content'] == text


async def test_duplicate_new_in_place_of_answer_is_repaired(task_repo, scope):
    await runtime(task_repo, [say('Ready!'), first()]).reply_ex(scope, 'one', U1)
    rows = records(task_repo, scope)
    text = 'Stock up on the groceries at 9 am.'
    duplicate = intake([dict(op='new', task=SHOP, quote=text, days_from_now=1, clock='09:00')])
    real = intake([change(rows[SHOP], text, clock='09:00')])
    result = await runtime(task_repo, [duplicate, real]).reply_ex(scope, 'two', text)
    assert [p['action']['task'] for p in result.proposals] == [SHOP]
    latest = records(task_repo, scope)
    assert latest[SHOP]['id'] == rows[SHOP]['id'] and latest[SHOP]['version'] == 2
    with task_repo.conn() as c:
        assert c.execute('SELECT count(*) AS n FROM task_intents').fetchone()['n'] == 3

@pytest.mark.parametrize('text',['همه کارامو پاک کن','هرچی کار انجام نشده دارمو پاک کن','clear all my pending tasks'])
async def test_bulk_clear_active_reminders_requires_confirmation(task_repo,scope,text):
    from donna.types import Action
    for task in ('First','Second'):
        prop=task_repo.stage(scope,str(uuid4()),Action(kind='create_reminder',task=task,due=datetime.now(timezone.utc)+timedelta(days=2)))
        assert task_repo.decision(scope,prop['id'],True)['status']=='applied'
    rt=runtime(task_repo,[])
    out=await rt.reply_ex(scope,str(uuid4()),text)
    assert len(out.proposals)==1 and out.proposals[0]['action']['kind']=='clear_reminders'
    assert len(task_repo.reminders(scope))==2
    id=out.proposals[0]['id']
    assert task_repo.decision(scope,id,True)['status']=='confirming'
    assert len(task_repo.reminders(scope))==2
    assert task_repo.decision(scope,id,True,True)['status']=='applied'
    assert task_repo.reminders(scope)==[]

def test_bulk_clear_does_not_match_negation_or_partial():
    from donna.agent import explicit_bulk_clear
    assert not explicit_bulk_clear('همه کارامو پاک نکن')
    assert not explicit_bulk_clear('همه کارامو پاک کن به جز خرید')
    assert not explicit_bulk_clear('Do not clear all my pending tasks')
