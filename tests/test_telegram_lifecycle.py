"""Message lifecycle (dedupe, bursts, anchors, serialization, overlong text) and approval-card
editing, against a real database and the fake Telegram transport. No network, no credentials."""
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from fake_telegram import buttons, press
from ux_harness import (FakeRuntime, World, assert_only_bot_messages_touched, fresh_update_id, make_case, stage)
from donna.controller import HELP, InboundMessage
from donna.outcome import Outcome
from donna.policy import BatchPolicy
from donna.store import PollerLock
from donna.transport import EditUnavailable, TransportError
from donna.types import Action


# ---------- inbound dedupe ----------
async def test_redelivered_updates_are_answered_once_even_after_a_restart(repo):
    w = World(repo)
    mid, upd = w.t.user_message_id(), fresh_update_id()
    msg = InboundMessage(w.user, w.user, 'private', mid, 'hello', None, upd)
    await w.ctl.on_message(msg)
    await w.ctl.on_message(msg)                                    # same update delivered twice
    await w.settle()
    assert len(w.runtime.calls) == 1 and len(w.t.visible(w.chat)) == 1
    restarted = w.controller()                                     # new process: empty in-memory state, same database
    await restarted.on_message(msg)
    await restarted.on_message(InboundMessage(w.user, w.user, 'private', mid, 'hello', None, fresh_update_id()))  # same message id, new update id
    await restarted.wait_idle(flush=True)
    assert len(w.runtime.calls) == 1 and len(w.t.visible(w.chat)) == 1
    # a different message that reuses an update id is also refused (update ids are unique)
    n = len(w.runtime.calls)
    await restarted.on_message(InboundMessage(w.user, w.user, 'private', w.t.user_message_id(), 'again', None, upd))
    await restarted.wait_idle(flush=True)
    assert len(w.runtime.calls) == n


async def test_redelivered_callback_is_not_applied_twice(repo):
    w = World(repo)
    cid = make_case(repo, w.scope)
    prop = stage(repo, w.scope, Action(kind='update_case', case_id=cid, expected_version=1, note='Phoned'))
    w.runtime.handler = lambda call: Outcome('Please review.', [prop], cid)
    await w.say('change it')
    await w.settle()
    card = w.t.visible(w.chat)[-1]
    data = press(card, 'Approve').data
    await w.click(card.message_id, data, callback_id='dup-cb-1')
    await w.click(card.message_id, data, callback_id='dup-cb-1')   # Telegram redelivery of the same callback query
    assert card.edits == 1 and len(w.rows("SELECT 1 FROM audit WHERE action_id=%s", prop['id'])) == 1
    assert repo.get_case(w.scope, cid)['version'] == 2


# ---------- bursts, anchors, serialization ----------
async def test_burst_is_one_ordered_turn_anchored_on_its_last_message(repo):
    w = World(repo)
    ids = [await w.say(t) for t in ('first thought', 'second thought', 'third thought')]
    await w.settle(flush=False)                                    # wait for the real debounce, not a forced flush
    assert [c.text for c in w.runtime.calls] == ['first thought\nsecond thought\nthird thought']
    assert w.runtime.calls[0].request_id == str(ids[-1])
    reply = w.t.visible(w.chat)
    assert len(reply) == 1 and reply[0].reply_to == ids[-1]        # quote-reply to the LAST coalesced input
    # durable ledger: every inbound message, and the explicit reply linkage of the answer
    assert [w.ledger(i)['direction'] for i in ids] == ['in', 'in', 'in']
    out = w.ledger(reply[0].message_id)
    assert out['direction'] == 'out' and out['kind'] == 'reply' and out['reply_to'] == ids[-1]
    assert_only_bot_messages_touched(w)


async def test_reply_threads_and_commands_are_not_merged_and_order_is_preserved(repo):
    # reply_mode='always' makes every answer's anchor deterministic (what 'auto' does is covered separately)
    w = World(repo, batch=BatchPolicy(debounce_s=0.3, max_wait_s=3.0, reply_mode='always'))
    one = await w.say('one')
    two = await w.say('two', reply_to=7)
    three = await w.say('three', reply_to=7)
    cmd = await w.say('/help')
    four = await w.say('four')
    await w.settle(flush=False)
    assert [c.text for c in w.runtime.calls] == ['one', 'two\nthree', 'four']       # the command never reaches the model
    assert [c.request_id for c in w.runtime.calls] == [str(one), str(three), str(four)]
    assert w.runtime.calls[1].reply_to == '7'                                       # the user's own reply thread is preserved
    sent = w.t.visible(w.chat)
    assert [m.text for m in sent] == ['echo: one', 'echo: two\nthree', HELP, 'echo: four']   # order preserved
    assert [m.reply_to for m in sent] == [one, three, None, four]                   # each answer has its own anchor; /help is not quoted
    assert w.ledger(cmd)['kind'] == 'command'
    assert w.ledger(two)['reply_to'] == 7 and w.ledger(three)['reply_to'] == 7


async def test_lone_message_is_not_quoted_unless_policy_says_so(repo):
    w = World(repo)
    await w.say('just saying hi')
    await w.settle()
    assert w.t.visible(w.chat)[0].reply_to is None
    always = World(repo, batch=BatchPolicy(debounce_s=0.3, max_wait_s=3.0, reply_mode='always'))
    mid = await always.say('just saying hi')
    await always.settle()
    assert always.t.visible(always.chat)[0].reply_to == mid


async def test_chat_is_serialized_and_newer_input_gets_the_older_answer_quoted(repo):
    started, gate = asyncio.Event(), asyncio.Event()

    async def handler(call):
        if call.text == 'first':
            started.set()
            await gate.wait()
    w = World(repo, FakeRuntime(handler))
    id1 = await w.say('first')
    await asyncio.wait_for(started.wait(), 5)
    id2 = await w.say('second')                                    # arrives while the first turn is still running
    await asyncio.sleep(0.1)
    assert len(w.runtime.calls) == 1                               # not started concurrently: one worker per chat
    gate.set()
    await w.settle(flush=False)
    assert [c.text for c in w.runtime.calls] == ['first', 'second'] and w.runtime.max_active == 1
    sent = w.t.visible(w.chat)
    assert [m.text for m in sent] == ['echo: first', 'echo: second']
    assert sent[0].reply_to == id1                                 # something newer arrived, so the answer names its input
    assert sent[1].reply_to in (id2, None)


async def test_two_chats_are_independent(repo):
    release = asyncio.Event()

    async def slow(call):
        if call.text == 'slow':
            await release.wait()
    a = World(repo, FakeRuntime(slow))
    b = World(repo, FakeRuntime())
    await a.say('slow')
    running = asyncio.create_task(a.settle())                      # flushes A's batch; its turn now blocks on `release`
    await asyncio.sleep(0.2)
    assert len(a.runtime.calls) == 1
    await b.say('quick')
    await b.settle()
    assert [m.text for m in b.t.visible(b.chat)] == ['echo: quick']  # chat B is not blocked by chat A's running turn
    release.set()
    await running
    assert [m.text for m in a.t.visible(a.chat)] == ['echo: slow']


async def test_unauthorised_and_group_chats_are_ignored(repo):
    w = World(repo)
    await w.say('hi', as_user=w.stranger)
    await w.ctl.on_message(InboundMessage(w.chat, w.user, 'group', w.t.user_message_id(), 'hi', None, 1))
    await w.settle()
    assert w.runtime.calls == [] and w.t.sent() == []


# ---------- overlong text, failures, no duplicate responses ----------
async def test_overlong_reply_is_split_within_telegram_limits(repo):
    w = World(repo, FakeRuntime(lambda call: Outcome('word ' * 3000)))
    await w.say('write a lot')
    await w.settle()
    parts = w.t.visible(w.chat)
    assert len(parts) == 4 and all(len(m.text) <= 4096 for m in parts) and sum(m.text.count('word') for m in parts) == 3000
    assert [m.reply_to for m in parts[1:]] == [None, None, None]   # only the first part may carry a reply anchor
    w2 = World(repo, FakeRuntime(lambda call: Outcome('word ' * 20000)))
    await w2.say('write far too much')
    await w2.settle()
    parts = w2.t.visible(w2.chat)
    assert len(parts) == 4 and parts[-1].text.endswith('(shortened)') and all(len(m.text) <= 4096 for m in parts)


async def test_overlong_inbound_burst_is_split_into_separate_turns(repo):
    w = World(repo)
    await w.say('a' * 4000)
    await w.say('b' * 4000)                                        # together 8001 chars > batch.max_chars (7000)
    await w.settle()
    assert [len(c.text) for c in w.runtime.calls] == [4000, 4000]


async def test_failed_send_is_reported_once_and_the_turn_is_not_rerun(repo):
    w = World(repo)
    w.t.fail('send', TransportError('network'), times=1)           # the answer itself cannot be delivered
    mid = await w.say('hello')
    await w.settle()
    assert len(w.runtime.calls) == 1
    assert [m.text for m in w.t.visible(w.chat)] == ['Sorry, something went wrong with that message. Nothing was changed.']
    await w.ctl.on_message(InboundMessage(w.user, w.user, 'private', mid, 'hello', None, fresh_update_id()))   # redelivery
    await w.settle()
    assert len(w.runtime.calls) == 1 and len(w.t.visible(w.chat)) == 1


async def test_model_failure_is_a_single_safe_message(repo):
    def boom(call):
        raise RuntimeError('provider down')
    w = World(repo, FakeRuntime(boom))
    await w.say('hello')
    await w.settle()
    sent = w.t.visible(w.chat)
    assert len(sent) == 1 and 'I have not changed your cases' in sent[0].text


# ---------- approval cards are edited in place ----------
async def proposal_world(repo, action_kwargs=None, **world_kw):
    w = World(repo, **world_kw)
    cid = make_case(repo, w.scope, 'Cardco', 'Planner')
    action = Action(**(action_kwargs or dict(kind='update_case', case_id=cid, expected_version=1, note='Phoned recruiter', event_kind='call')))
    prop = stage(repo, w.scope, action)
    w.runtime.handler = lambda call: Outcome('Please review.', [prop], cid) if call.text == 'change it' else None
    await w.say('change it')
    await w.settle()
    return w, cid, prop, w.t.visible(w.chat)[-1]


async def test_approval_updates_the_existing_card_instead_of_sending_a_new_message(repo):
    w, cid, prop, card = await proposal_world(repo)
    assert [m.text for m in w.t.visible(w.chat)][0] == 'Please review.' and len(w.t.visible(w.chat)) == 2
    assert w.ledger(card.message_id)['kind'] == 'approval_card' and w.ledger(card.message_id)['ref_id'] == prop['id']
    cb = await w.click(card.message_id, press(card, 'Approve').data)
    assert w.last_answer() == (cb, 'Saved', False)
    order = [c[0] for c in w.t.calls if c[0] in ('answer', 'edit')]
    assert order == ['answer', 'edit']                                 # the callback is answered BEFORE the card is edited
    assert card.keyboard is None and 'Phoned recruiter' in card.text and card.text.endswith('✅ Change saved.')
    assert len(w.t.visible(w.chat)) == 2 and card.edits == 1           # no extra message for a trivial status
    assert w.ledger(card.message_id)['status'] == 'resolved'
    assert repo.get_case(w.scope, cid)['version'] == 2
    assert len(w.rows("SELECT 1 FROM audit WHERE action_id=%s", prop['id'])) == 1
    await w.settle()
    assert_only_bot_messages_touched(w)


async def test_second_click_and_concurrent_clicks_edit_and_apply_once(repo):
    w, cid, prop, card = await proposal_world(repo)
    data = press(card, 'Approve').data
    await asyncio.gather(w.click(card.message_id, data), w.click(card.message_id, data))
    again = await w.click(card.message_id, data)                       # and a late third tap
    assert w.last_answer()[0] == again
    assert card.edits == 1 and w.t.count('edit') == 1 and len(w.t.visible(w.chat)) == 2
    assert repo.get_case(w.scope, cid)['version'] == 2 and len(w.rows("SELECT 1 FROM audit WHERE action_id=%s", prop['id'])) == 1
    await w.settle()


async def test_edit_failure_falls_back_to_exactly_one_status_message(repo):
    w, cid, prop, card = await proposal_world(repo)
    w.t.fail('edit', EditUnavailable('message too old'), times=5)
    await w.click(card.message_id, press(card, 'Approve').data)
    assert w.t.count('edit') == 1                                      # one attempt, no retry loop
    shown = w.t.visible(w.chat)
    assert len(shown) == 3 and shown[-1].text == '✅ Change saved.' and shown[-1].reply_to == card.message_id
    assert repo.get_case(w.scope, cid)['version'] == 2
    # if even the fallback cannot be sent, nothing raises and nothing loops
    w2, cid2, prop2, card2 = await proposal_world(repo)
    w2.t.fail('edit', EditUnavailable('gone'), times=5)
    w2.t.fail('send', TransportError('down'), times=5)
    await w2.click(card2.message_id, press(card2, 'Approve').data)
    assert w2.t.count('edit') == 1 and w2.t.count('send') == 3 and repo.get_case(w2.scope, cid2)['version'] == 2
    assert w2.last_answer()[1] == 'Saved'


async def test_reject_changes_nothing_and_marks_the_card(repo):
    w, cid, prop, card = await proposal_world(repo)
    await w.click(card.message_id, press(card, 'Cancel').data)
    assert card.text.endswith('⛔ Cancelled. No change.') and card.keyboard is None
    assert repo.get_case(w.scope, cid)['version'] == 1
    assert w.rows("SELECT status FROM approvals WHERE id=%s", prop['id'])[0]['status'] == 'rejected'


async def test_wrong_scope_taps_cannot_decide_or_touch_the_card(repo):
    w, cid, prop, card = await proposal_world(repo)
    data = press(card, 'Approve').data
    for who, text in ((w.other, 'Approval unavailable'), (w.stranger, 'Not authorised')):
        c = await w.click(card.message_id, data, as_user=who)
        assert w.last_answer() == (c, text, True)
    assert card.edits == 0 and card.keyboard is not None and repo.get_case(w.scope, cid)['version'] == 1
    assert w.rows("SELECT status FROM approvals WHERE id=%s", prop['id'])[0]['status'] == 'pending'


async def test_expired_approval_is_reported_on_the_card(repo):
    w, cid, prop, card = await proposal_world(repo)
    with repo.conn() as c:
        c.execute("UPDATE approvals SET expires_at=now()-interval '1 second' WHERE id=%s", (prop['id'],))
    await w.click(card.message_id, press(card, 'Approve').data)
    assert w.last_answer()[1] == 'Approval expired' and card.text.endswith('⌛ Approval expired.') and card.keyboard is None
    assert repo.get_case(w.scope, cid)['version'] == 1


async def test_destructive_approval_confirms_in_place_then_applies(repo):
    w = World(repo)
    cid = make_case(repo, w.scope, 'Delco', 'Analyst')
    prop = stage(repo, w.scope, Action(kind='delete_case', case_id=cid, expected_version=1))
    w.runtime.handler = lambda call: Outcome('Delete it?', [prop], cid)
    await w.say('delete it')
    await w.settle()
    card = w.t.visible(w.chat)[-1]
    await w.click(card.message_id, press(card, 'Approve').data)
    assert w.last_answer()[1] == 'A second confirmation is required.'
    assert [b.text for b in buttons(card)] == ['Confirm deletion/cancellation', 'Cancel'] and card.edits == 1   # same message, new buttons
    assert len(w.t.visible(w.chat)) == 2 and repo.inventory(w.scope) != []
    await w.say('/pending')                                            # a confirming approval stays recoverable
    await w.settle()
    newest = w.t.visible(w.chat)[-1]
    assert [b.text for b in buttons(newest)] == ['Confirm deletion/cancellation', 'Cancel'] and card.keyboard is None
    await w.click(newest.message_id, press(newest, 'Confirm').data)
    assert newest.text.endswith('✅ Change saved.') and repo.inventory(w.scope) == []
    await w.settle()


async def test_pending_resend_leaves_exactly_one_live_card(repo):
    w, cid, prop, card = await proposal_world(repo)
    await w.say('/pending')
    await w.settle()
    newest = w.t.visible(w.chat)[-1]
    assert newest.message_id != card.message_id and card.keyboard is None and 'Moved to a newer message' in card.text
    assert [m['message_id'] for m in w.store.cards_for(w.scope, 'approval', prop['id'], True)] == [newest.message_id]
    await w.click(card.message_id, 'a:' + prop['id'])                  # a tap on the superseded card still decides the same approval once
    assert repo.get_case(w.scope, cid)['version'] == 2 and newest.text.endswith('✅ Change saved.')
    await w.say('/pending')
    await w.settle()
    assert w.t.visible(w.chat)[-1].text == 'No pending approvals.'
    assert_only_bot_messages_touched(w)


async def test_database_error_during_approval_still_answers_and_changes_nothing(repo, monkeypatch):
    w, cid, prop, card = await proposal_world(repo)

    def boom(*a, **k):
        raise RuntimeError('db down')
    monkeypatch.setattr(repo, 'decision', boom)
    c = await w.click(card.message_id, press(card, 'Approve').data)
    assert w.last_answer() == (c, 'Something went wrong. Please try again.', True)
    assert card.edits == 0 and card.keyboard is not None
    monkeypatch.undo()
    assert repo.get_case(w.scope, cid)['version'] == 1


async def test_card_over_the_review_limit_is_refused_not_truncated(repo):
    w = World(repo)
    cid = make_case(repo, w.scope, 'Longco', 'Analyst')
    prop = stage(repo, w.scope, Action(kind='update_case', case_id=cid, expected_version=1, note='n' * 4000))
    w.runtime.handler = lambda call: Outcome('Review this.', [prop], cid)
    await w.say('big change')
    await w.settle()
    shown = w.t.visible(w.chat)
    assert [m.text for m in shown][-1].startswith('The proposed action is too long') and not any(buttons(m) for m in shown)


# ---------- single poller ----------
def test_only_one_poller_lock_holder_at_a_time(repo):
    name = 'test-poller-' + uuid4().hex
    a, b = PollerLock(repo.dsn, name), PollerLock(repo.dsn, name)
    assert a.acquire() is True and b.acquire() is False
    with pytest.raises(RuntimeError):
        with b:
            pass
    a.release()
    assert b.acquire() is True
    b.release()
    with PollerLock(repo.dsn, name):
        pass
    other = PollerLock(repo.dsn, 'another-bot-' + uuid4().hex)
    assert other.acquire() is True                                 # other bots are independent
    other.release()
