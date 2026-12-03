"""Dynamic clarification choices against a real database and the fake Telegram transport.
Demonstrates: model proposes content only; server tokens; durable owner/chat-scoped storage;
selection becomes a user turn; mutations still need the approval card; stale / double click /
foreign scope / expiry / free text are all refused or handled without acting twice."""
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from fake_telegram import buttons, press
from ux_harness import (FakeRuntime, Scripted, World, assert_only_bot_messages_touched, call, make_case, rt_settings, say, tool_ctx)
from donna.agent import AgentRuntime, Context, ask_user_choice, make_agent, propose_action
from donna.choices import FREE_TEXT_LABEL, ResolvedOption
from donna.outcome import Outcome
from donna.retrieval import Retriever
from donna.store import TelegramStore
from donna.types import Action, Scope


def future(days=1):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


# ---------- the tool: content in, nothing executed ----------
def test_choice_tool_is_opt_in_and_original_tool_set_is_unchanged():
    assert 'ask_user_choice' not in {t.name for t in make_agent().tools}
    names = {t.name for t in make_agent(choices=True).tools}
    assert names == {'resolve_case', 'select_case', 'read_case', 'search_memory', 'list_inventory', 'list_reminders', 'propose_action', 'ask_user_choice'}


async def test_tool_validates_server_side_and_writes_nothing(repo):
    scope, other = Scope(owner=str(uuid4()), chat='ux'), Scope(owner=str(uuid4()), chat='ux')
    mine, theirs = make_case(repo, scope, 'Mine', 'Analyst'), make_case(repo, other, 'Theirs', 'Analyst')
    mine2 = make_case(repo, scope, 'Mine', 'Engineer')
    ctx = Context(repo, Retriever(repo, None), scope, 'turn', store=TelegramStore(repo), timezone='UTC')
    run = lambda req: ask_user_choice.on_invoke_tool(tool_ctx(ctx, 'ask_user_choice'), json.dumps({'request': req}))
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    out = await run({'question': 'When?', 'kind': 'date_time', 'options': [{'value': past}, {'value': future()}]})
    assert 'Invalid question' in out and ctx.question is None
    out = await run({'question': 'Which?', 'kind': 'candidate', 'options': [{'case_id': mine}, {'case_id': theirs}]})  # foreign case id
    assert 'Invalid question' in out and ctx.question is None
    ok = await run({'question': 'Which Mine role?', 'kind': 'candidate', 'options': [{'case_id': mine}, {'case_id': mine2}]})
    assert 'Question recorded' in ok and ctx.question is not None
    assert [o.label for o in ctx.question[1]] == ['Mine – Analyst (tracked)', 'Mine – Engineer (tracked)']
    assert 'Only one question' in await run({'question': 'Again?', 'kind': 'yes_no'})
    update = Action(kind='update_case', case_id=mine, expected_version=1, note='x')
    ctx.resolved.add(mine)  # target resolved, so only the pending question can block the proposal
    assert 'already asked' in await propose_action.on_invoke_tool(tool_ctx(ctx, 'propose_action'), json.dumps({'action': update.model_dump(mode='json')}))
    with repo.conn() as c:  # the tool stored nothing and staged nothing: persistence happens only after a successful run
        assert c.execute("SELECT count(*) n FROM questions WHERE owner=%s", (scope.owner,)).fetchone()['n'] == 0
        assert c.execute("SELECT count(*) n FROM approvals WHERE owner=%s AND status IN ('pending','confirming')", (scope.owner,)).fetchone()['n'] == 0


async def test_model_never_sees_telegram_message_ids(repo):
    scope = Scope(owner=str(uuid4()), chat='ux')
    model = Scripted([say('one'), say('two')])
    rt = AgentRuntime(repo, Retriever(repo, None), rt_settings(donna_enable_choices=False), model=model)
    await rt.reply_ex(scope, '900001', 'first message')
    await rt.reply_ex(scope, '900002', 'second message')
    seen = str(model.inputs[1])
    assert 'recent_history' in seen and 'first message' in seen and 'message_id' not in seen and '900001' not in seen
    assert 'ask_user_choice' not in {t.name for t in rt.agent.tools}   # legacy settings keep the original tool set


# ---------- end to end: dynamic options -> tap -> user turn -> approval card ----------
async def test_dynamic_choice_lifecycle_end_to_end(repo):
    w = World(repo)
    a, b = make_case(repo, w.scope, 'Acme', 'Data Analyst'), make_case(repo, w.scope, 'Acme', 'Engineer')
    note = Action(kind='update_case', case_id=a, expected_version=1, note='Interview moved', event_kind='note')
    model = Scripted([
        # turn 1: the model finds two candidates and asks (content only)
        call('resolve_case', {'query': 'Acme'}),
        call('ask_user_choice', {'request': {'question': 'Which Acme role do you mean?', 'kind': 'candidate',
                                              'options': [{'case_id': a}, {'case_id': b}], 'allow_free_text': True}}),
        say('I found two roles.'),
        # turn 2 (after the tap): the user's selection is a normal turn; changes still need an approval card
        call('select_case', {'case_id': a}),
        call('propose_action', {'action': note.model_dump(mode='json')}),
        say('Please approve the note.')])
    w.service.runtime = AgentRuntime(repo, Retriever(repo, None), rt_settings(), model=model)

    await w.say('update the Acme job')
    await w.settle()
    shown = w.t.visible(w.chat)
    assert len(shown) == 1                                              # model text + deterministic question in ONE message
    card = shown[0]
    assert card.text.startswith('I found two roles.') and 'Which Acme role do you mean?' in card.text and card.reply_to is None
    assert [x.text for x in buttons(card)] == ['Acme – Data Analyst (tracked)', 'Acme – Engineer (tracked)', FREE_TEXT_LABEL]  # server-labelled
    assert all(x.data.startswith('c:') and len(x.data.encode()) <= 64 for x in buttons(card))
    tokens = [x.data[2:] for x in buttons(card)]
    q = w.rows("SELECT * FROM questions WHERE owner=%s AND chat=%s", w.scope.owner, w.scope.chat)
    assert len(q) == 1 and q[0]['status'] == 'open' and q[0]['kind'] == 'candidate' and q[0]['message_id'] == card.message_id
    assert q[0]['expires_at'] > datetime.now(timezone.utc)
    opts = w.rows("SELECT token,status,kind,case_id FROM question_options WHERE question_id=%s ORDER BY ordinal", q[0]['id'])
    assert [o['token'] for o in opts] == tokens and {o['status'] for o in opts} == {'unused'} and tokens[0] not in card.text
    assert str(opts[0]['case_id']) == a and opts[2]['kind'] == 'free_text'
    assert repo.get_case(w.scope, a)['version'] == 1 and not w.rows("SELECT 1 FROM approvals WHERE owner=%s AND status IN ('pending','confirming')", w.scope.owner)  # nothing written/staged yet

    cid = await w.click(card.message_id, press(card, 'Data Analyst').data)
    assert w.last_answer() == (cid, 'Selected: Acme – Data Analyst (tracked)', False)   # answered promptly with the choice
    assert card.keyboard is None and '✅ Acme – Data Analyst (tracked)' in card.text and card.edits == 1   # card edited in place
    await w.settle()
    turns = repo.recent(w.scope)
    assert any(t['role'] == 'user' and t['content'].startswith('[Button answer]') and f'Selected case id: {a}' in t['content'] for t in turns)
    after = w.t.visible(w.chat)
    assert [m.message_id for m in after][0] == card.message_id and len(after) == 3   # card, model reply, approval card
    approval = after[2]
    assert [x.text for x in buttons(approval)] == ['Approve', 'Cancel'] and 'Interview moved' in approval.text
    assert repo.get_case(w.scope, a)['version'] == 1                    # a selection is not an approval

    n_before = len(w.t.visible(w.chat))
    replay = await w.click(card.message_id, f'c:{tokens[0]}')           # replayed tap on the same option
    assert w.last_answer() == (replay, 'Already answered.', False)
    other = await w.click(card.message_id, f'c:{tokens[1]}')            # a different option of an answered question
    assert w.last_answer()[0] == other and w.last_answer()[2] is True and 'no longer active' in w.last_answer()[1]
    await w.settle()
    assert len(w.t.visible(w.chat)) == n_before and len(w.rows("SELECT 1 FROM approvals WHERE owner=%s AND status IN ('pending','confirming')", w.scope.owner)) == 1

    ok = await w.click(approval.message_id, press(approval, 'Approve').data)   # existing human approval, now in place
    assert w.last_answer() == (ok, 'Saved', False)
    assert approval.keyboard is None and 'Change saved.' in approval.text and approval.edits == 1
    assert len(w.t.visible(w.chat)) == n_before                         # no extra message for the status
    j = repo.get_case(w.scope, a)
    assert j['version'] == 2 and j['events'][0]['summary'] == 'Interview moved'
    assert '✅ Acme – Data Analyst (tracked)' in card.text              # a stale tap did not overwrite the card's selection
    await w.settle()
    assert_only_bot_messages_touched(w)


async def test_selected_value_for_dates_comes_back_as_a_typed_user_turn(repo):
    w = World(repo)
    when = [future(1), future(2)]
    model = Scripted([call('ask_user_choice', {'request': {'question': 'When should I remind you?', 'kind': 'date_time',
                                                            'options': [{'value': when[0]}, {'value': when[1]}], 'allow_free_text': False}}),
                      say(''), say('Noted, shall I set that reminder?')])
    w.service.runtime = AgentRuntime(repo, Retriever(repo, None), rt_settings(), model=model)
    await w.say('remind me tomorrow')
    await w.settle()
    card = w.t.visible(w.chat)[0]
    assert len(buttons(card)) == 2                                      # allow_free_text=False: no Other button
    await w.click(card.message_id, buttons(card)[1].data)
    await w.settle()
    user_turn = next(t for t in repo.recent(w.scope) if t['content'].startswith('[Button answer]'))
    assert f'Selected date/time: {when[1]}' in user_turn['content']


async def test_yes_no_has_fixed_server_rendering(repo):
    w = World(repo)
    w.service.runtime = AgentRuntime(repo, Retriever(repo, None), rt_settings(),
                                     model=Scripted([call('ask_user_choice', {'request': {'question': 'Mark it as rejected?', 'kind': 'yes_no', 'allow_free_text': False}}), say('')]))
    await w.say('they said no')
    await w.settle()
    assert [x.text for x in buttons(w.t.visible(w.chat)[0])] == ['Yes', 'No']


# ---------- durable state, scope, staleness, expiry, free text (controller + store; model replaced by a fake) ----------
def asking(w, label_a='Alpha', label_b='Beta', ttl=15, free_text=True, trigger='ask'):
    def handler(call):
        if call.text != trigger:
            return None
        q = w.store.create_question(call.scope, call.request_id, 'Pick one', 'option',
                                    [ResolvedOption('choice', label_a, 'a'), ResolvedOption('choice', label_b, 'b')], free_text, ttl)
        return Outcome('', [], None, q)
    return handler


async def question_card(w, trigger='ask'):
    await w.say(trigger)
    await w.settle()
    return w.t.visible(w.chat)[-1]


async def test_foreign_scope_and_unauthorised_taps_are_refused_without_state_change(repo):
    w = World(repo, FakeRuntime())
    w.runtime.handler = asking(w)
    card = await question_card(w)
    token = buttons(card)[0].data
    calls = len(w.runtime.calls)
    for who, text in ((w.other, 'This button is not available.'), (w.stranger, 'Not authorised')):
        cid = await w.click(card.message_id, token, as_user=who)
        assert w.last_answer() == (cid, text, True)
    await w.settle()
    q = w.rows("SELECT status FROM questions WHERE owner=%s", w.scope.owner)[0]
    assert q['status'] == 'open' and len(w.runtime.calls) == calls and card.keyboard is not None and card.edits == 0
    assert w.rows("SELECT count(*) n FROM question_options WHERE owner=%s AND status='used'", w.scope.owner)[0]['n'] == 0
    assert w.store.select_choice(Scope(owner=str(w.other), chat=str(w.other)), token[2:], card.message_id)['status'] == 'foreign'
    assert w.store.select_choice(w.scope, 'doesnotexist00', card.message_id)['status'] == 'unknown'
    # a tap from a different message than the stored card is stale and does not consume the option
    assert w.store.select_choice(w.scope, token[2:], card.message_id + 999)['status'] == 'stale'
    assert w.store.select_choice(w.scope, token[2:], card.message_id)['status'] == 'ok'


async def test_double_click_selects_once(repo):
    import asyncio
    w = World(repo, FakeRuntime())
    w.runtime.handler = asking(w)
    card = await question_card(w)
    token = buttons(card)[0].data
    n = len(w.runtime.calls)
    await asyncio.gather(w.click(card.message_id, token), w.click(card.message_id, token))   # two concurrent taps
    await w.settle()
    answers = [a[1] for a in w.t.answers]
    assert sorted(answers) == ['Already answered.', 'Selected: Alpha']
    assert len(w.runtime.calls) == n + 1 and card.edits == 1            # exactly one user turn, one edit
    assert w.rows("SELECT count(*) n FROM question_options WHERE owner=%s AND status='used'", w.scope.owner)[0]['n'] == 1


async def test_new_question_supersedes_old_one_and_disables_its_buttons(repo):
    w = World(repo, FakeRuntime())
    w.runtime.handler = asking(w)
    first = await question_card(w)
    old_token = buttons(first)[0].data
    second = await question_card(w)
    assert second.message_id != first.message_id and first.keyboard is None and 'Replaced by a newer question' in first.text
    assert w.rows("SELECT status FROM questions WHERE id=(SELECT question_id FROM question_options WHERE token=%s)", old_token[2:])[0]['status'] == 'superseded'
    n = len(w.runtime.calls)
    cid = await w.click(first.message_id, old_token)
    assert w.last_answer() == (cid, 'This question is no longer active.', True)
    await w.settle()
    assert len(w.runtime.calls) == n and second.keyboard is not None


async def test_expired_question_cannot_be_answered_and_sweep_disables_buttons(repo):
    w = World(repo, FakeRuntime())
    w.runtime.handler = asking(w, ttl=1)
    card = await question_card(w)
    token = buttons(card)[0].data
    assert await w.ctl.sweep(now=datetime.now(timezone.utc) + timedelta(minutes=5)) >= 1    # silent in-place expiry
    assert card.keyboard is None and 'expired' in card.text
    n = len(w.runtime.calls)
    cid = await w.click(card.message_id, token)
    assert w.last_answer()[0] == cid and w.last_answer()[2] is True
    assert w.store.select_choice(w.scope, token[2:], card.message_id, now=datetime.now(timezone.utc) + timedelta(minutes=5))['status'] in ('stale', 'expired')
    await w.settle()
    assert len(w.runtime.calls) == n
    # an expired-but-unswept question is refused at tap time and its card is disabled
    w2 = World(repo, FakeRuntime())
    w2.runtime.handler = asking(w2, ttl=0)
    card2 = await question_card(w2)
    await w2.click(card2.message_id, buttons(card2)[0].data)
    assert w2.last_answer()[1] == 'This question has expired.' and card2.keyboard is None
    assert w2.rows("SELECT status FROM questions WHERE owner=%s", w2.scope.owner)[0]['status'] == 'expired'


async def test_free_text_option_then_typed_answer_is_consumed_once(repo):
    w = World(repo, FakeRuntime())
    w.runtime.handler = asking(w)
    card = await question_card(w)
    cid = await w.click(card.message_id, press(card, 'Other').data)
    assert w.last_answer() == (cid, 'Type your answer in the chat.', False)
    assert card.keyboard is None and 'Waiting for your answer' in card.text
    assert w.rows("SELECT status FROM questions WHERE owner=%s", w.scope.owner)[0]['status'] == 'awaiting_text'
    assert len(w.runtime.calls) == 1                                    # the tap alone starts no model turn
    await w.say('next Tuesday at ten')
    await w.settle()
    typed = w.runtime.calls[-1].text
    assert typed.startswith('[Typed answer to your button question]') and 'Question: "Pick one"' in typed and 'Answer: next Tuesday at ten' in typed
    assert 'Answered in your own words' in card.text
    await w.say('thanks')
    await w.settle()
    assert w.runtime.calls[-1].text == 'thanks'                         # consumed: later messages are ordinary


async def test_quote_replying_to_an_open_question_answers_it_as_free_text(repo):
    w = World(repo, FakeRuntime())
    w.runtime.handler = asking(w)
    card = await question_card(w)
    token = buttons(card)[0].data
    await w.say('none of these, call them Friday', reply_to=card.message_id)
    await w.settle()
    assert w.runtime.calls[-1].text.startswith('[Typed answer to your button question]')
    assert w.rows("SELECT status FROM questions WHERE owner=%s", w.scope.owner)[0]['status'] == 'answered_text'
    token_state = w.rows("SELECT status FROM question_options WHERE owner=%s AND kind='choice'", w.scope.owner)
    assert {r['status'] for r in token_state} == {'void'}               # remaining tokens can no longer be used
    n = len(w.runtime.calls)
    cid = await w.click(card.message_id, token)                         # a late tap on the old button
    assert w.last_answer() == (cid, 'This question is no longer active.', True)
    await w.settle()
    assert len(w.runtime.calls) == n


async def test_unrelated_plain_text_does_not_consume_an_open_question(repo):
    w = World(repo, FakeRuntime())
    w.runtime.handler = asking(w)
    card = await question_card(w)
    await w.say('by the way, thanks!')
    await w.settle()
    assert w.runtime.calls[-1].text == 'by the way, thanks!' and card.keyboard is not None
    assert w.rows("SELECT status FROM questions WHERE owner=%s", w.scope.owner)[0]['status'] == 'open'

async def test_independent_tasks_and_missing_time_stay_separate(repo):
    w=World(repo)
    due=future()
    # A single typed inventory replaces incremental create calls. The validated date button
    # supplies the final slot directly, including after a worker restart.
    parts = ['Remind me to call Ali', 'and email Sara tomorrow at two,', 'and buy roast chicken.']
    dt = datetime.fromisoformat(due)
    changes = [dict(op='new', quote=part, task=task, day=str(dt.date()), clock=dt.time().isoformat())
               for part, task in zip(parts, ['Call Ali', 'Email Sara'])]
    changes.append(dict(op='new', quote=parts[2], task='Buy roast chicken',
                        question='When should I remind you to buy the roast chicken?', choices=[due, future(2)]))
    model=Scripted([call('interpret_turn', {'plan': {'route':'tasks','changes':changes}})], scripted_intake=True)
    w.service.runtime=AgentRuntime(repo,Retriever(repo,None),rt_settings(),model=model)
    await w.say('Remind me to call Ali and email Sara tomorrow at two, and buy roast chicken.')
    await w.settle()
    cards=w.t.visible(w.chat)
    approvals=[c for c in cards if any(b.text=='Approve' for b in buttons(c))]
    assert len(approvals)==2
    assert all(('Call Ali' in c.text) != ('Email Sara' in c.text) for c in approvals)
    question=next(c for c in cards if 'roast chicken?' in c.text)
    await w.click(question.message_id,buttons(question)[0].data)
    await w.settle()
    approvals=[c for c in w.t.visible(w.chat) if any(b.text=='Approve' for b in buttons(c))]
    assert len(approvals)==3
    for card in approvals:
        await w.click(card.message_id,press(card,'Approve').data)
    assert {r['task'] for r in repo.reminders(w.scope)}=={'Call Ali','Email Sara','Buy roast chicken'}
