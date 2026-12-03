"""Reminder notifications against a real database and the fake Telegram transport.
Time is injected (tick(now=...)), so nothing sleeps. Policy under test (see README): first send is a
new alerting card; repeat 1 is a quiet in-place edit; repeats >= escalate_from replace the card with a
new alerting one and retire the previous own card; the last repeat is followed by a silent 'exhausted'
edit; failures are capped; Done/Snooze/Dismiss are explicit and idempotent."""
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from fake_telegram import buttons, press
from ux_harness import World, assert_only_bot_messages_touched, make_reminder
from donna.policy import ReminderPolicy
from donna.transport import DeleteUnavailable, EditUnavailable, Forbidden, RetryAfter, TransportError
from donna.types import Action


def secs(n):
    return timedelta(seconds=n)


def setup(repo, **policy):
    w = World(repo, reminder=ReminderPolicy(**({'repeat_seconds': 120, 'max_repeats': 3, 'escalate_from': 2, 'max_attempts': 3,
                                                 'retry_delay_seconds': 30, 'snooze_minutes': 10, 'max_snoozes': 2, 'lease_seconds': 60} | policy)))
    rid, due = make_reminder(w)
    return w, rid, due + secs(1)


def state(w, rid):
    return w.notices.view(w.scope, rid)


def open_approvals(w):
    """Approvals still waiting for a human (setup approvals are already applied)."""
    return w.rows("SELECT action->>'kind' k FROM approvals WHERE owner=%s AND status IN ('pending','confirming')", w.scope.owner)


# ---------- first notification ----------
async def test_first_notification_is_one_card_with_buttons_and_case_context(repo):
    w, rid, T = setup(repo)
    assert await w.notifier.tick(T - secs(5)) == 0                       # not due yet
    assert await w.notifier.tick(T) == 1
    card, = w.t.visible(w.chat)
    assert 'Call recruiter' in card.text and 'Remco – Analyst' in card.text and 'Due: ' in card.text and 'Reminder 1 of 4' in card.text
    assert [b.text for b in buttons(card)] == ['✅ Done', '😴 Snooze 10m', '🔕 Dismiss']
    v = state(w, rid)
    assert v['state'] == 'notified' and v['sent_count'] == 1 and v['message_id'] == card.message_id and v['next_at'] == T + secs(120)
    assert w.ledger(card.message_id)['kind'] == 'reminder' and w.ledger(card.message_id)['direction'] == 'out'
    assert w.rows("SELECT delivered_at FROM reminders WHERE id=%s", rid)[0]['delivered_at'] is not None
    assert await w.notifier.tick(T + secs(60)) == 0 and len(w.t.visible(w.chat)) == 1   # no repeat before the interval
    assert state(w, rid)['rstatus'] == 'pending'                         # notification state never changes the business reminder


# ---------- repeats: same card, then escalation by replacement ----------
async def test_repeats_edit_the_same_card_then_escalate_with_replacement_and_stop(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    a, = w.t.visible(w.chat)
    assert await w.notifier.tick(T + secs(119)) == 0
    # repeat 1 (< escalate_from=2): quiet, same message edited in place, nothing new is sent
    assert await w.notifier.tick(T + secs(120)) == 1
    assert [m.message_id for m in w.t.visible(w.chat)] == [a.message_id] and a.edits == 1 and w.t.count('send') == 1
    assert 'Reminder 2 of 4' in a.text and state(w, rid)['sent_count'] == 2
    # repeat 2 (>= escalate_from): an edit would not alert, so a NEW card is sent, recorded, then the old own card removed
    await w.notifier.tick(T + secs(240))
    b, = w.t.visible(w.chat)
    assert b.message_id != a.message_id and a.deleted and 'Reminder 3 of 4' in b.text and w.t.count('send') == 2
    assert w.ledger(b.message_id)['status'] == 'active' and w.ledger(a.message_id)['status'] == 'deleted'
    assert state(w, rid)['message_id'] == b.message_id
    # repeat 3: again one new card, one retired
    await w.notifier.tick(T + secs(360))
    c, = w.t.visible(w.chat)
    assert b.deleted and 'Reminder 4 of 4' in c.text and w.t.count('send') == 3 and state(w, rid)['sent_count'] == 4
    # after the last notification: one more interval, then a silent edit to 'exhausted' and nothing more is ever sent
    assert await w.notifier.tick(T + secs(479)) == 0
    await w.notifier.tick(T + secs(480))
    assert state(w, rid)['state'] == 'exhausted' and 'No answer after 4 reminders' in c.text and w.t.count('send') == 3
    for later in (600, 5000, 10**6):
        assert await w.notifier.tick(T + secs(later)) == 0
    assert w.t.count('send') == 3 and len(w.t.visible(w.chat)) == 1       # bounded: 1 + max_repeats notifications, one visible card
    assert [d[1] for d in w.t.deleted] == [a.message_id, b.message_id]
    assert_only_bot_messages_touched(w)


async def test_escalation_policy_extremes(repo):
    # escalate_from=1: every repeat alerts (each is a replacement)
    w, rid, T = setup(repo, escalate_from=1, max_repeats=2)
    for i in range(3):
        await w.notifier.tick(T + secs(120 * i))
    assert w.t.count('send') == 3 and w.t.count('edit') == 0 and len(w.t.visible(w.chat)) == 1
    # escalate_from beyond max_repeats: only the first alerts, repeats are silent edits of one card
    w, rid, T = setup(repo, escalate_from=99, max_repeats=2)
    for i in range(3):
        await w.notifier.tick(T + secs(120 * i))
    assert w.t.count('send') == 1 and w.t.count('edit') == 2 and w.t.count('delete') == 0
    # max_repeats=0: one notification, then exhausted
    w, rid, T = setup(repo, max_repeats=0)
    await w.notifier.tick(T)
    await w.notifier.tick(T + secs(120))
    assert w.t.count('send') == 1 and state(w, rid)['state'] == 'exhausted'


async def test_quiet_repeat_whose_card_cannot_be_edited_is_replaced_once(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    a, = w.t.visible(w.chat)
    w.t.fail('edit', EditUnavailable('message to edit not found'), times=3)
    await w.notifier.tick(T + secs(120))
    b, = w.t.visible(w.chat)
    assert b.message_id != a.message_id and a.deleted and w.t.count('edit') == 1 and w.t.count('send') == 2
    assert state(w, rid)['sent_count'] == 2 and state(w, rid)['message_id'] == b.message_id


async def test_failed_delete_does_not_loop_or_spam(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    await w.notifier.tick(T + secs(120))
    a, = w.t.visible(w.chat)
    w.t.fail('delete', DeleteUnavailable('message is too old'), times=10)
    await w.notifier.tick(T + secs(240))                                  # escalation: B sent, deleting A fails once
    shown = w.t.visible(w.chat)
    b = shown[-1]
    assert len(shown) == 2 and not a.deleted and w.t.count('delete') == 1
    assert a.keyboard is None and 'replaced by a newer reminder' in a.text     # one best-effort attempt to disable its buttons
    assert w.ledger(a.message_id)['status'] == 'delete_failed' and w.ledger(b.message_id)['status'] == 'active'
    await w.notifier.tick(T + secs(360))                                  # next escalation: exactly one delete attempt for B, none for A again
    assert w.t.count('delete') == 2 and w.t.count('send') == 3
    assert [m.message_id for m in w.t.visible(w.chat) if m.keyboard] == [w.t.visible(w.chat)[-1].message_id]   # only the newest card is live
    # delete AND the button-stripping edit both failing: still no exception, no extra attempts
    w2, rid2, T2 = setup(repo)
    await w2.notifier.tick(T2)
    await w2.notifier.tick(T2 + secs(120))
    w2.t.fail('delete', DeleteUnavailable('x'), times=10)
    w2.t.fail('edit', EditUnavailable('x'), times=10)
    await w2.notifier.tick(T2 + secs(240))
    assert w2.t.count('delete') == 1 and w2.t.count('edit') == 2 and w2.t.count('send') == 2   # 1 earlier edit + 1 failed strip; never more
    await w2.notifier.tick(T2 + secs(250))
    assert w2.t.count('delete') == 1 and w2.t.count('send') == 2


async def test_only_own_transient_reminder_cards_are_ever_deleted(repo):
    w, rid, T = setup(repo)
    user_msg = await w.say('hello there')
    await w.settle()
    approval_card_id = w.t.visible(w.chat)[-1].message_id                 # the bot's reply to the user (not a reminder card)
    for i in range(5):
        await w.notifier.tick(T + secs(120 * i))
    reminder_ids = {w.ledger(m.message_id)['message_id'] for m in w.t.sent(w.chat) if w.ledger(m.message_id)['kind'] == 'reminder'}
    assert {d[1] for d in w.t.deleted} <= reminder_ids and approval_card_id not in {d[1] for d in w.t.deleted} and user_msg not in {d[1] for d in w.t.deleted}
    await w.notifier._retire(w.scope, w.chat, user_msg)                   # even if asked: not provably ours
    await w.notifier._retire(w.scope, w.chat, approval_card_id)
    await w.notifier._retire(w.scope, w.chat, 987654321)
    assert not any(c[0] == 'delete' and c[2] in (user_msg, approval_card_id, 987654321) for c in w.t.calls)
    assert w.rows("SELECT count(*) n FROM turns WHERE owner=%s", w.scope.owner)[0]['n'] >= 1   # conversation history untouched


# ---------- bounded retries, leases, races ----------
async def test_send_failures_are_capped_then_the_reminder_is_marked_failed(repo):
    w, rid, T = setup(repo)
    w.t.fail('send', TransportError('network'), times=50)
    assert await w.notifier.tick(T) == 1 and state(w, rid)['attempts'] == 1 and state(w, rid)['next_at'] == T + secs(30)
    assert await w.notifier.tick(T + secs(10)) == 0                       # backoff: not retried early
    await w.notifier.tick(T + secs(31))
    await w.notifier.tick(T + secs(62))
    v = state(w, rid)
    assert v['state'] == 'failed' and v['attempts'] == 3
    assert w.rows("SELECT last_error FROM reminder_notices WHERE reminder_id=%s", rid)[0]['last_error'] == 'TransportError'
    for later in (100, 1000, 10**6):
        assert await w.notifier.tick(T + secs(later)) == 0
    assert w.t.count('send') == 3 and w.t.visible(w.chat) == []           # exactly max_attempts tries, then silence
    assert w.rows("SELECT status FROM reminders WHERE id=%s", rid)[0]['status'] == 'pending'   # the business reminder is untouched
    assert 'delivery failed' in await w.ctl._reminder_list(w.scope)


async def test_retry_after_is_honoured_and_forbidden_is_permanent(repo):
    w, rid, T = setup(repo)
    w.t.fail('send', RetryAfter(300))
    await w.notifier.tick(T)
    assert state(w, rid)['next_at'] == T + secs(300)
    assert await w.notifier.tick(T + secs(100)) == 0 and w.t.count('send') == 1
    assert await w.notifier.tick(T + secs(301)) == 1 and len(w.t.visible(w.chat)) == 1
    w2, rid2, T2 = setup(repo)
    w2.t.fail('send', Forbidden('bot was blocked by the user'))
    await w2.notifier.tick(T2)
    assert state(w2, rid2)['state'] == 'failed' and w2.t.count('send') == 1
    await w2.notifier.tick(T2 + secs(10**5))
    # The global scheduler can process the first chat; the forbidden chat must never retry.
    assert state(w2, rid2)['state'] == 'failed'
    assert sum(c[0]=='send' and c[1]==w2.chat for c in w2.t.calls)==1


async def test_failed_edit_attempt_is_retried_as_the_same_action(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    a, = w.t.visible(w.chat)
    w.t.fail('edit', TransportError('timeout'), times=1)                  # a transient error, not 'edit unavailable'
    await w.notifier.tick(T + secs(120))
    assert w.t.count('send') == 1 and state(w, rid)['attempts'] == 1 and state(w, rid)['sent_count'] == 1   # nothing new sent
    await w.notifier.tick(T + secs(151))                                  # retry after retry_delay: edits again (still no new message)
    assert w.t.count('send') == 1 and a.edits == 1 and state(w, rid)['sent_count'] == 2 and state(w, rid)['attempts'] == 0


async def test_one_failing_reminder_does_not_block_the_others(repo):
    w, rid, T = setup(repo)
    rid2, due2 = make_reminder(w, task='Second task')
    w.t.fail('send', TransportError('first send fails'), times=1)
    assert await w.notifier.tick(max(T, due2 + secs(1))) == 2
    assert len(w.t.visible(w.chat)) == 1                                  # one failed, the other was still delivered


async def test_claims_are_exclusive_leased_and_fenced(repo):
    w, rid, T = setup(repo)
    a, b = await asyncio.gather(asyncio.to_thread(w.notices.claim, w.policy, T), asyncio.to_thread(w.notices.claim, w.policy, T))
    assert len(a) + len(b) == 1                                           # two workers, one claim
    row = (a or b)[0]
    assert row['action'] == 'first' and w.notices.claim(w.policy, T + secs(30)) == []          # still leased
    again = w.notices.claim(w.policy, T + secs(61))                       # lease expired: crash recovery
    assert len(again) == 1 and again[0]['revision'] == row['revision'] + 1
    assert w.notices.complete_send(row, message_id=1, now=T, policy=w.policy) is False          # the stale worker is fenced out
    assert w.notices.complete_send(again[0], message_id=2, now=T + secs(61), policy=w.policy) is True
    assert w.notices.claim(w.policy, T, owners=['someone-else']) == []
    assert state(w, rid)['message_id'] == 2


async def test_click_during_an_escalation_wins_and_the_unmanaged_card_is_removed(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    await w.notifier.tick(T + secs(120))
    a, = w.t.visible(w.chat)

    def user_taps_done_while_the_new_card_is_being_sent(chat, text):
        w.t.on_send = None
        assert w.notices.ack(w.scope, rid, 'done', w.policy)['status'] == 'ok'
    w.t.on_send = user_taps_done_while_the_new_card_is_being_sent
    await w.notifier.tick(T + secs(240))                                  # escalation in flight when the click lands
    visible = w.t.visible(w.chat)
    assert [m.message_id for m in visible] == [a.message_id]              # the freshly sent card was retired again
    assert a.keyboard is None and 'Completed.' in a.text               # and the old card shows the truth
    v = state(w, rid)
    assert v['state'] == 'closed' and v['sent_count'] == 2 and v['message_id'] == a.message_id
    assert await w.notifier.tick(T + secs(10**5)) == 0


# ---------- explicit clicks ----------
async def test_done_completes_once_without_second_approval(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    card, = w.t.visible(w.chat)
    cb = await w.click(card.message_id, press(card, 'Done').data)
    assert w.last_answer() == (cb, 'Completed.', False)
    assert card.keyboard is None and 'Completed.' in card.text and card.edits == 1
    assert len(w.t.visible(w.chat)) == 1
    v=state(w,rid)
    assert v['state']=='closed' and v['rstatus']=='completed' and v['rversion']==2
    assert open_approvals(w)==[]
    await w.click(card.message_id, f'n:d:{rid}')
    assert state(w,rid)['rversion']==2
    for later in (120,10**4):
        assert await w.notifier.tick(T+secs(later))==0
    assert len(w.t.visible(w.chat))==1
    await w.settle()
    assert_only_bot_messages_touched(w)


async def test_dismiss_acknowledges_without_any_business_write(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    card, = w.t.visible(w.chat)
    cb = await w.click(card.message_id, press(card, 'Dismiss').data)
    assert w.last_answer() == (cb, 'Dismissed.', False)
    assert 'Dismissed' in card.text and card.keyboard is None
    v = state(w, rid)
    assert v['state'] == 'acknowledged' and v['ack_action'] == 'dismiss' and v['rstatus'] == 'pending'
    assert open_approvals(w) == []                                        # nothing staged: dismissing is not a business write
    assert await w.notifier.tick(T + secs(10**4)) == 0 and len(w.t.visible(w.chat)) == 1


async def test_snooze_pauses_then_reminds_again_with_a_fresh_cycle_and_is_capped(repo):
    w, rid, T = setup(repo, max_snoozes=1)
    await w.notifier.tick(T)
    a, = w.t.visible(w.chat)
    cb = await w.click(a.message_id, press(a, 'Snooze').data)
    assert w.last_answer() == (cb, 'Snoozed for 10 min.', False)
    assert a.keyboard is None and 'Snoozed until' in a.text
    v = state(w, rid)
    assert v['state'] == 'snoozed' and v['snooze_count'] == 1 and v['rstatus'] == 'pending'
    again = await w.click(a.message_id, f'n:s:{rid}')                      # repeated snooze tap while snoozed
    assert w.last_answer() == (again, 'Already handled.', False) and state(w, rid)['snooze_count'] == 1
    for t in (120, 300, 500):
        assert await w.notifier.tick(T + secs(t)) == 0                    # snoozed: no repeats
    assert len(w.t.visible(w.chat)) == 1
    later = T + timedelta(minutes=30)                                     # past snoozed_until (real now + 10 min)
    await w.notifier.tick(later)
    b, = w.t.visible(w.chat)
    assert b.message_id != a.message_id and a.deleted and 'Reminder 1 of 4' in b.text and len(buttons(b)) == 3   # fresh cycle, new alert
    assert state(w, rid)['state'] == 'notified' and state(w, rid)['sent_count'] == 1
    limit = await w.click(b.message_id, press(b, 'Snooze').data)
    assert w.last_answer() == (limit, 'Snooze limit reached. Choose Done or Dismiss.', True)
    assert state(w, rid)['state'] == 'notified' and b.keyboard is not None
    await w.notifier.tick(later + secs(120))                              # still escalating normally after the refused snooze
    assert state(w, rid)['sent_count'] == 2


async def test_stale_and_foreign_reminder_taps_are_refused(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    card, = w.t.visible(w.chat)
    c = await w.click(card.message_id, press(card, 'Done').data, as_user=w.other)
    assert w.last_answer() == (c, 'Reminder not found.', True) and state(w, rid)['state'] == 'notified' and card.edits == 0
    c = await w.click(card.message_id, press(card, 'Done').data, as_user=w.stranger)
    assert w.last_answer() == (c, 'Not authorised', True)
    c = await w.click(card.message_id, f'n:d:{uuid4()}')
    assert w.last_answer() == (c, 'Reminder not found.', True)
    c = await w.click(card.message_id, 'n:d:not-a-uuid')
    assert w.last_answer() == (c, 'This button is no longer valid.', True)
    assert state(w, rid)['state'] == 'notified' and card.keyboard is not None


async def test_tap_on_a_card_of_a_cancelled_reminder_is_refused_and_disarmed(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    card, = w.t.visible(w.chat)
    p = w.repo.stage(w.scope, str(uuid4()), Action(kind='cancel_reminder', reminder_id=rid, expected_version=1))
    assert w.repo.decision(w.scope, p['id'], True)['status'] == 'applied'
    c = await w.click(card.message_id, press(card, 'Done').data)
    assert w.last_answer() == (c, 'This reminder is no longer pending.', True)
    assert card.keyboard is None and 'Cancelled' in card.text
    assert open_approvals(w) == []                                        # no completion was staged for a cancelled reminder


# ---------- business changes reflected on the live card ----------
async def test_cancelled_or_completed_reminders_are_cleaned_up_silently(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    card, = w.t.visible(w.chat)
    p = w.repo.stage(w.scope, str(uuid4()), Action(kind='cancel_reminder', reminder_id=rid, expected_version=1))
    w.repo.decision(w.scope, p['id'], True)
    assert await w.notifier.tick(T + secs(5)) == 1                        # cleanup pass: no repeat, no new message
    assert w.t.count('send') == 1 and 'Cancelled' in card.text and card.keyboard is None and state(w, rid)['state'] == 'closed'
    assert await w.notifier.tick(T + secs(10**5)) == 0


async def test_reschedule_starts_a_new_cycle_and_replaces_the_old_card(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    a, = w.t.visible(w.chat)
    new_due = datetime.now(timezone.utc) + timedelta(hours=2)
    p = w.repo.stage(w.scope, str(uuid4()), Action(kind='reschedule_reminder', reminder_id=rid, expected_version=1, due=new_due))
    assert w.repo.decision(w.scope, p['id'], True)['status'] == 'applied'
    await w.notifier.on_reminder_changed(w.scope, rid)
    assert a.keyboard is None and 'Rescheduled' in a.text
    v = state(w, rid)
    assert v['state'] == 'scheduled' and v['sent_count'] == 0 and v['cycle'] == 2
    assert await w.notifier.tick(T + secs(600)) == 0                       # not due again yet
    await w.notifier.tick(new_due + secs(1))
    b, = w.t.visible(w.chat)
    assert b.message_id != a.message_id and a.deleted and 'Reminder 1 of 4' in b.text


async def test_reminder_for_a_deleted_case_stops_notifying(repo):
    w, rid, T = setup(repo)
    await w.notifier.tick(T)
    card, = w.t.visible(w.chat)
    case = state(w, rid)['job_id']
    p = w.repo.stage(w.scope, str(uuid4()), Action(kind='delete_case', case_id=case, expected_version=1))
    w.repo.decision(w.scope, p['id'], True)
    w.repo.decision(w.scope, p['id'], True, True)                          # two-step destructive approval
    await w.notifier.tick(T + secs(130))
    assert w.t.count('send') == 1 and state(w, rid)['state'] == 'closed' and card.keyboard is None
