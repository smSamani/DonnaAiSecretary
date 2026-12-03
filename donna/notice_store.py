"""Reminder notification state machine (durable). Pure persistence; no Telegram calls.

States of reminder_notices.state (the business reminder row is untouched by notification state):
  scheduled     nothing sent yet for the current cycle (initial, or after a reschedule)
  notified      a card is live and the reminder is unacknowledged; repeats are scheduled via next_at
  snoozed       the user snoozed; becomes due again at snoozed_until
  acknowledged  the user tapped Done or Dismiss; never repeats again
  exhausted     all notifications were sent without an answer; nothing more is sent
  failed        delivery failed permanently or max_attempts consecutive times; nothing more is sent
  closed        the business reminder is no longer pending (completed / cancelled / deleted case)

Concurrency: claim() takes row locks (FOR UPDATE SKIP LOCKED), sets a lease and bumps `revision`.
A worker records its outcome with a compare-and-swap on that revision, so a click (which also bumps
the revision) or a second worker can never be overwritten by a stale result.
"""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from .policy import ReminderPolicy
from .repository import encoded
from .types import Scope
from uuid import uuid4

_VIEW = """SELECT n.reminder_id,n.owner,n.chat,n.state,n.intent,n.cycle,n.sent_count,n.attempts,n.next_at,n.snoozed_until,
 n.snooze_count,n.lease_until,n.revision,n.message_id,n.message_revision,n.acknowledged_at,n.ack_action,
 r.task,r.due,r.status rstatus,r.version rversion,r.job_id,j.company,j.role
 FROM reminder_notices n JOIN reminders r ON r.id=n.reminder_id AND r.owner=n.owner AND r.chat=n.chat
 LEFT JOIN jobs j ON j.id=r.job_id AND j.owner=r.owner AND j.chat=r.chat AND j.deleted_at IS NULL"""


def utcnow():
    return datetime.now(timezone.utc)


def plan(n: dict, policy: ReminderPolicy, now: datetime) -> str | None:
    """Which action a claimed row needs, or None if it is not (or no longer) eligible.
    Pure; this is the precise escalation policy:
      first     new alerting card (first notification of a cycle)
      quiet     repeat k < escalate_from: silent in-place edit of the live card
      alert     repeat k >= escalate_from: new alerting card, then retire the previous own card
      finalize  all notifications sent and one more interval elapsed: silent edit to 'exhausted'
      cleanup   business reminder no longer pending: silent edit to its final text, state closed
    A failed delivery keeps its planned action (`intent`) and is replayed after the retry delay."""
    st = n['state']
    if n['lease_until'] is not None and n['lease_until'] > now:
        return None
    if n['rstatus'] != 'pending':
        return 'cleanup' if st in ('notified', 'exhausted', 'snoozed', 'acknowledged') else None
    if st in ('scheduled', 'snoozed'):
        if n['next_at'] is not None and n['next_at'] > now:
            return None
        if st == 'snoozed' and (n['snoozed_until'] is None or n['snoozed_until'] > now):
            return None
        if st == 'scheduled' and n['due'] > now:
            return None
        return n['intent'] if n['attempts'] > 0 and n['intent'] else 'first'
    if st == 'notified':
        if n['next_at'] is None or n['next_at'] > now:
            return None
        if n['attempts'] > 0 and n['intent']:
            return n['intent']
        if n['sent_count'] >= policy.total_notifications:
            return 'finalize'
        return 'alert' if n['sent_count'] >= policy.escalate_from else 'quiet'
    return None


class NoticeStore:
    def __init__(self, repo):
        self.repo = repo

    def view(self, s: Scope, reminder_id: str):
        with self.repo.conn() as c:
            row = c.execute(_VIEW + " WHERE n.reminder_id=%s AND n.owner=%s AND n.chat=%s", (reminder_id, s.owner, s.chat)).fetchone()
            return row

    def claim(self, policy: ReminderPolicy, now: datetime | None = None, limit: int = 5, owners: list[str] | None = None):
        """Claim up to `limit` rows needing work and return them as views with an `action`.
        The lease lasts policy.lease_seconds; a crashed worker's rows become claimable again."""
        now = now or utcnow()
        out = []
        with self.repo.conn() as c:
            ids = c.execute(
                """SELECT r.id FROM reminders r LEFT JOIN reminder_notices n ON n.reminder_id=r.id
                   WHERE (%(owners)s::text[] IS NULL OR r.owner=ANY(%(owners)s::text[]))
                   AND (n.lease_until IS NULL OR n.lease_until<=%(now)s) AND (
                     (r.status='pending' AND r.due<=%(now)s AND ((n.reminder_id IS NULL AND r.delivered_at IS NULL)
                        OR (n.state='scheduled' AND (n.next_at IS NULL OR n.next_at<=%(now)s))))
                     OR (r.status='pending' AND n.state='notified' AND n.next_at<=%(now)s)
                     OR (r.status='pending' AND n.state='snoozed' AND n.snoozed_until<=%(now)s AND (n.next_at IS NULL OR n.next_at<=%(now)s))
                     OR (r.status<>'pending' AND n.state IN ('notified','exhausted','snoozed','acknowledged')))
                   ORDER BY r.due LIMIT %(limit)s FOR UPDATE OF r SKIP LOCKED""",
                {'now': now, 'limit': limit, 'owners': owners}).fetchall()
            for r in ids:
                c.execute("INSERT INTO reminder_notices(reminder_id,owner,chat) SELECT id,owner,chat FROM reminders WHERE id=%s ON CONFLICT DO NOTHING", (r['id'],))
                n = c.execute(_VIEW + " WHERE n.reminder_id=%s FOR UPDATE OF n", (r['id'],)).fetchone()
                action = plan(n, policy, now) if n else None  # re-check under the notice lock
                if action is None:
                    continue
                intent = action if action in ('first', 'quiet', 'alert') else None
                row = c.execute(
                    "UPDATE reminder_notices SET lease_until=%s,revision=revision+1,intent=coalesce(%s,intent),updated_at=%s "
                    "WHERE reminder_id=%s RETURNING revision", (now + timedelta(seconds=policy.lease_seconds), intent, now, r['id'])).fetchone()
                n['revision'] = row['revision']
                n['intent'] = intent or n['intent']
                n['action'] = action
                out.append(n)
        return out

    def complete_send(self, row: dict, *, message_id: int, now: datetime, policy: ReminderPolicy) -> bool:
        """Record a successful send/edit. False if the fenced revision is stale (a click or another
        worker got there first); the caller must then reconcile instead of assuming success."""
        first = row['action'] == 'first'
        with self.repo.conn() as c:
            ok = c.execute(
                "UPDATE reminder_notices SET state='notified',intent=NULL,attempts=0,sent_count=CASE WHEN %s THEN 1 ELSE sent_count+1 END,"
                "next_at=%s,lease_until=NULL,message_id=%s,message_revision=message_revision+1,revision=revision+1,last_error=NULL,updated_at=%s "
                "WHERE reminder_id=%s AND owner=%s AND chat=%s AND revision=%s RETURNING revision",
                (first, now + timedelta(seconds=policy.repeat_seconds), int(message_id), now,
                 row['reminder_id'], row['owner'], row['chat'], row['revision'])).fetchone()
            if ok and first:
                c.execute("UPDATE reminders SET delivered_at=coalesce(delivered_at,%s) WHERE id=%s AND owner=%s AND chat=%s",
                          (now, row['reminder_id'], row['owner'], row['chat']))
            return ok is not None

    def fail_send(self, row: dict, *, now: datetime, policy: ReminderPolicy, permanent: bool = False,
                  retry_after: float | None = None, error: str = '') -> str | None:
        """Record a failed delivery. Returns the resulting state, or None if the revision was stale.
        Bounded: after max_attempts consecutive failures (or a permanent one) the state is 'failed'."""
        attempts = row['attempts'] + 1
        failed = permanent or attempts >= policy.max_attempts
        delay = max(policy.retry_delay_seconds, min(float(retry_after or 0), 600.0))
        state = 'failed' if failed else row['state']
        with self.repo.conn() as c:
            ok = c.execute(
                "UPDATE reminder_notices SET attempts=%s,state=%s,next_at=%s,lease_until=NULL,revision=revision+1,last_error=%s,updated_at=%s "
                "WHERE reminder_id=%s AND owner=%s AND chat=%s AND revision=%s RETURNING state",
                (attempts, state, None if failed else now + timedelta(seconds=delay), error[:200], now,
                 row['reminder_id'], row['owner'], row['chat'], row['revision'])).fetchone()
            return ok['state'] if ok else None

    def settle(self, row: dict, state: str, now: datetime) -> bool:
        """Terminal transition for 'finalize' (exhausted) and 'cleanup' (closed), fenced."""
        assert state in ('exhausted', 'closed')
        with self.repo.conn() as c:
            ok = c.execute(
                "UPDATE reminder_notices SET state=%s,next_at=NULL,lease_until=NULL,revision=revision+1,updated_at=%s "
                "WHERE reminder_id=%s AND owner=%s AND chat=%s AND revision=%s RETURNING revision",
                (state, now, row['reminder_id'], row['owner'], row['chat'], row['revision'])).fetchone()
            return ok is not None

    def release(self, row: dict) -> None:
        """Give the lease back without a state change (used when the delivery was abandoned)."""
        with self.repo.conn() as c:
            c.execute("UPDATE reminder_notices SET lease_until=NULL,revision=revision+1 WHERE reminder_id=%s AND owner=%s AND chat=%s AND revision=%s",
                      (row['reminder_id'], row['owner'], row['chat'], row['revision']))

    def close_if_not_pending(self, s: Scope, reminder_id: str, now: datetime | None = None):
        """After an approved complete/cancel: mark the notice closed. Returns the fresh view."""
        now = now or utcnow()
        with self.repo.conn() as c:
            c.execute("UPDATE reminder_notices n SET state='closed',next_at=NULL,lease_until=NULL,revision=revision+1,updated_at=%s "
                      "FROM reminders r WHERE n.reminder_id=%s AND n.owner=%s AND n.chat=%s AND r.id=n.reminder_id AND r.status<>'pending' "
                      "AND n.state<>'closed'", (now, reminder_id, s.owner, s.chat))
        return self.view(s, reminder_id)

    def ack(self, s: Scope, reminder_id: str, action: str, policy: ReminderPolicy, now: datetime | None = None) -> dict:
        """Apply an explicit button press: action in done | snooze | dismiss. Idempotent and race-safe:
        the notice row is locked and the transition is decided from its current state.
        status: ok | already | closed | inactive | snooze_limit | unknown."""
        assert action in ('done', 'snooze', 'dismiss')
        now = now or utcnow()
        with self.repo.conn() as c:
            n = c.execute(_VIEW + " WHERE n.reminder_id=%s AND n.owner=%s AND n.chat=%s FOR UPDATE OF n,r", (reminder_id, s.owner, s.chat)).fetchone()
            if not n:
                return {'status': 'unknown'}
            if n['rstatus'] != 'pending' or n['state'] == 'closed':
                return {'status': 'closed', 'view': n}
            st = n['state']
            if st == 'acknowledged' or (st == 'snoozed' and action == 'snooze'):
                return {'status': 'already', 'view': n}
            if st not in ('notified', 'exhausted', 'snoozed'):
                return {'status': 'inactive', 'view': n}  # scheduled/failed: no live notification to answer
            if action == 'snooze':
                if n['snooze_count'] >= policy.max_snoozes:
                    return {'status': 'snooze_limit', 'view': n}
                c.execute("UPDATE reminder_notices SET state='snoozed',snoozed_until=%s,snooze_count=snooze_count+1,sent_count=0,attempts=0,"
                          "intent=NULL,next_at=NULL,lease_until=NULL,ack_action='snooze',cycle=cycle+1,revision=revision+1,updated_at=%s WHERE reminder_id=%s",
                          (now + timedelta(minutes=policy.snooze_minutes), now, reminder_id))
            elif action=='done':
                # The scoped, live Done button is explicit user confirmation. Complete the
                # reminder and close its notice in the same transaction, never another approval.
                c.execute("UPDATE reminders SET status='completed',version=version+1 WHERE id=%s AND owner=%s AND chat=%s AND status='pending'",(reminder_id,s.owner,s.chat))
                c.execute("UPDATE reminder_notices SET state='closed',acknowledged_at=%s,ack_action='done',next_at=NULL,lease_until=NULL,revision=revision+1,updated_at=%s WHERE reminder_id=%s",(now,now,reminder_id))
                c.execute("INSERT INTO audit(id,owner,chat,action_id,outcome,action_type,target_id) VALUES(%s,%s,%s,%s,'applied','complete_reminder',%s)",(uuid4(),s.owner,s.chat,uuid4(),reminder_id))
            else:
                c.execute("UPDATE reminder_notices SET state='acknowledged',acknowledged_at=%s,ack_action=%s,next_at=NULL,lease_until=NULL,"
                          "revision=revision+1,updated_at=%s WHERE reminder_id=%s", (now, action, now, reminder_id))
            fresh = c.execute(_VIEW + " WHERE n.reminder_id=%s", (reminder_id,)).fetchone()
            return {'status': 'ok', 'action': action, 'view': fresh}

    def listing(self, s: Scope):
        """Pending reminders with their notification state (for /reminders)."""
        with self.repo.conn() as c:
            return encoded(c.execute(
                "SELECT r.id,r.task,r.due,n.state notice_state,n.sent_count,n.snoozed_until,j.company,j.role FROM reminders r "
                "LEFT JOIN reminder_notices n ON n.reminder_id=r.id LEFT JOIN jobs j ON j.id=r.job_id AND j.owner=r.owner AND j.chat=r.chat AND j.deleted_at IS NULL "
                "WHERE r.owner=%s AND r.chat=%s AND r.status='pending' ORDER BY r.due LIMIT 20", (s.owner, s.chat)).fetchall())
