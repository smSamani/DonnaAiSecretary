"""Durable Telegram interaction state: inbound dedupe, message ledger with reply linkage,
clarification questions with single-use option tokens, and the single-poller advisory lock.

Every method is synchronous (callers use asyncio.to_thread) and scoped by owner+chat.
`now` is injectable so lifecycle/expiry behaviour is testable without sleeping.
"""
from __future__ import annotations
from contextlib import nullcontext
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
import psycopg
from .choices import FREE_TEXT_LABEL, ResolvedOption
from .repository import encoded
from .types import Scope


def utcnow():
    return datetime.now(timezone.utc)


class TelegramStore:
    def __init__(self, repo):
        self.repo = repo

    # ---- inbound dedupe -------------------------------------------------------------------
    def claim_inbound(self, s: Scope, kind: str, ext_id, update_id: int | None = None) -> bool:
        """True exactly once per (chat, kind, ext_id) and per update_id. A redelivered Telegram
        update (same message id or same update id) returns False."""
        with self.repo.conn() as c:
            row = c.execute(
                "INSERT INTO inbound_events(chat,kind,ext_id,owner,update_id) VALUES(%s,%s,%s,%s,%s) "
                "ON CONFLICT DO NOTHING RETURNING ext_id",
                (s.chat, kind, str(ext_id), s.owner, update_id)).fetchone()
            return row is not None

    def finish_inbound(self, s: Scope, kind: str, ext_id):
        with self.repo.conn() as c:
            c.execute("UPDATE inbound_events SET status='processed',processed_at=now() WHERE chat=%s AND kind=%s AND ext_id=%s",
                      (s.chat, kind, str(ext_id)))

    # ---- message ledger -------------------------------------------------------------------
    def record_message(self, s: Scope, message_id: int, direction: str, kind: str, *, reply_to: int | None = None,
                       ref_kind: str | None = None, ref_id: str | None = None, batch_id: UUID | None = None, raw_text: str | None = None):
        with self.repo.conn() as c:
            c.execute(
                "INSERT INTO tg_messages(owner,chat,message_id,direction,kind,reply_to,ref_kind,ref_id,batch_id,raw_text) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (s.owner, s.chat, int(message_id), direction, kind, None if reply_to is None else int(reply_to),
                 ref_kind, ref_id, batch_id, raw_text))

    def bind_input_group(self, s, request_id, message_ids):
        with self.repo.conn() as c:
            c.execute("UPDATE tg_messages SET turn_request=%s WHERE owner=%s AND chat=%s AND direction='in' AND message_id=ANY(%s)",
                      (request_id, s.owner, s.chat, message_ids))

    def get_message(self, s: Scope, message_id: int):
        with self.repo.conn() as c:
            row = c.execute("SELECT * FROM tg_messages WHERE owner=%s AND chat=%s AND message_id=%s",
                            (s.owner, s.chat, int(message_id))).fetchone()
            return encoded(row) if row else None

    def cards_for(self, s: Scope, ref_kind: str, ref_id: str, active_only: bool = False):
        with self.repo.conn() as c:
            return encoded(c.execute(
                "SELECT * FROM tg_messages WHERE owner=%s AND chat=%s AND direction='out' AND ref_kind=%s AND ref_id=%s "
                "AND (NOT %s OR status='active') ORDER BY message_id",
                (s.owner, s.chat, ref_kind, str(ref_id), active_only)).fetchall())

    def max_message_id(self, s: Scope) -> int:
        with self.repo.conn() as c:
            return int(c.execute("SELECT coalesce(max(message_id),0) m FROM tg_messages WHERE owner=%s AND chat=%s",
                                 (s.owner, s.chat)).fetchone()['m'])

    def update_message(self, s: Scope, message_id: int, *, status: str | None = None,
                       expect_revision: int | None = None) -> int | None:
        """Compare-and-swap on a ledger row. Returns the new revision, or None when the expected
        revision is stale (somebody else changed the card first)."""
        with self.repo.conn() as c:
            row = c.execute(
                "UPDATE tg_messages SET status=coalesce(%s,status),revision=revision+1,edited_at=now() "
                "WHERE owner=%s AND chat=%s AND message_id=%s AND (%s::int IS NULL OR revision=%s) RETURNING revision",
                (status, s.owner, s.chat, int(message_id), expect_revision, expect_revision)).fetchone()
            return row['revision'] if row else None

    # ---- clarification questions ----------------------------------------------------------
    def case_brief(self, s: Scope, case_id: str):
        """Owner+chat scoped lookup used to label candidate options (foreign ids return None)."""
        try:
            UUID(str(case_id))
        except ValueError:
            return None
        with self.repo.conn() as c:
            row = c.execute("SELECT id,company,role,status,created_at FROM jobs WHERE owner=%s AND chat=%s AND id=%s AND deleted_at IS NULL",
                            (s.owner, s.chat, str(case_id))).fetchone()
            return encoded(row) if row else None

    def create_question(self, s: Scope, request_id: str, prompt: str, kind: str, options: list[ResolvedOption],
                        allow_free_text: bool, ttl_minutes: int, now: datetime | None = None, *, connection=None, task_binding=(None, None)) -> dict:
        """Persist a question and its opaque single-use tokens. Any earlier open question in this
        chat is superseded (its tokens stop working); the superseded cards are returned so the
        caller can disable their buttons."""
        now = now or utcnow()
        qid = uuid4()
        rows = list(options)
        if allow_free_text:
            rows.append(ResolvedOption('free_text', FREE_TEXT_LABEL))
        with (nullcontext(connection) if connection is not None else self.repo.conn()) as c:
            old = c.execute("UPDATE questions SET status='superseded' WHERE owner=%s AND chat=%s AND status IN ('open','awaiting_text') "
                            "RETURNING id,message_id,card_text,prompt", (s.owner, s.chat)).fetchall()
            for o in old:
                c.execute("UPDATE question_options SET status='void' WHERE question_id=%s AND status='unused'", (o['id'],))
            c.execute("INSERT INTO questions(id,owner,chat,request_id,kind,prompt,allow_free_text,expires_at,task_intent_id,task_version) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                      (qid, s.owner, s.chat, str(request_id), kind, prompt, allow_free_text, now + timedelta(minutes=ttl_minutes), *task_binding))
            out = []
            for i, o in enumerate(rows):
                token = secrets.token_urlsafe(9)  # 12 chars, 72 bits; callback_data is 'c:'+token = 14 bytes
                c.execute("INSERT INTO question_options(token,question_id,owner,chat,ordinal,kind,label,value,case_id) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                          (token, qid, s.owner, s.chat, i, o.kind, o.label, o.value, o.case_id))
                out.append({'token': token, 'label': o.label, 'kind': o.kind})
        return {'id': str(qid), 'prompt': prompt, 'kind': kind, 'options': out,
                'expires_at': (now + timedelta(minutes=ttl_minutes)).isoformat(),
                'superseded': encoded([{'message_id': o['message_id'], 'card_text': o['card_text'], 'prompt': o['prompt']} for o in old])}

    def bind_question(self, s: Scope, question_id: str, message_id: int, card_text: str):
        """Link the sent card to its question. Callbacks must come from this message."""
        with self.repo.conn() as c:
            c.execute("UPDATE questions SET message_id=%s,card_text=%s WHERE owner=%s AND chat=%s AND id=%s",
                      (int(message_id), card_text, s.owner, s.chat, question_id))

    def get_question(self, s: Scope, question_id: str):
        with self.repo.conn() as c:
            row = c.execute("SELECT * FROM questions WHERE owner=%s AND chat=%s AND id=%s", (s.owner, s.chat, question_id)).fetchone()
            return encoded(row) if row else None

    def select_choice(self, s: Scope, token: str, message_id: int, now: datetime | None = None) -> dict:
        """Resolve a button press. Returns {'status': ...} where status is one of
        ok | replayed | stale | expired | foreign | unknown. Only 'ok' may lead to a user turn.
        The question row is locked, so concurrent double clicks produce exactly one 'ok'."""
        now = now or utcnow()
        with self.repo.conn() as c:
            probe = c.execute("SELECT owner,chat,question_id FROM question_options WHERE token=%s", (token,)).fetchone()
            if not probe:
                return {'status': 'unknown'}
            if probe['owner'] != s.owner or probe['chat'] != s.chat:
                return {'status': 'foreign'}  # token minted for another owner/chat: never act, reveal nothing
            q = c.execute("SELECT * FROM questions WHERE id=%s FOR UPDATE", (probe['question_id'],)).fetchone()
            o = c.execute("SELECT * FROM question_options WHERE token=%s", (token,)).fetchone()  # fresh snapshot after the lock
            base = {'question_id': str(q['id']), 'prompt': q['prompt'], 'card_text': q['card_text'], 'qkind': q['kind'],
                    'message_id': q['message_id'], 'label': o['label'], 'kind': o['kind'], 'value': o['value'],
                    'case_id': str(o['case_id']) if o['case_id'] else None}
            if q['message_id'] is not None and int(q['message_id']) != int(message_id):
                return {'status': 'stale'} | base
            if o['status'] == 'used' or (q['status'] in ('answered', 'answered_text') and q['answer_option'] == token):
                return {'status': 'replayed'} | base
            if q['status'] != 'open' or o['status'] != 'unused':
                return {'status': 'stale'} | base
            if q['expires_at'] <= now:
                c.execute("UPDATE questions SET status='expired' WHERE id=%s", (q['id'],))
                c.execute("UPDATE question_options SET status='void' WHERE question_id=%s AND status='unused'", (q['id'],))
                return {'status': 'expired'} | base
            c.execute("UPDATE question_options SET status='used',used_at=%s WHERE token=%s", (now, token))
            if o['kind'] == 'free_text':
                c.execute("UPDATE questions SET status='awaiting_text' WHERE id=%s", (q['id'],))
            else:
                c.execute("UPDATE questions SET status='answered',answer_option=%s,answered_at=%s WHERE id=%s", (token, now, q['id']))
            c.execute("UPDATE question_options SET status='void' WHERE question_id=%s AND status='unused'", (q['id'],))
            return {'status': 'ok'} | base

    def take_text_answer(self, s: Scope, reply_to: int | None, now: datetime | None = None):
        """A typed message answers a question when (a) the user pressed the free-text option, or
        (b) the message quotes the question card. Consumed at most once. Returns the question."""
        now = now or utcnow()
        with self.repo.conn() as c:
            q = c.execute(
                "SELECT id,prompt,message_id,card_text FROM questions WHERE owner=%s AND chat=%s AND expires_at>%s "
                "AND (status='awaiting_text' OR (status='open' AND message_id IS NOT NULL AND message_id=%s)) "
                "ORDER BY created_at DESC LIMIT 1 FOR UPDATE",
                (s.owner, s.chat, now, reply_to)).fetchone()
            if not q:
                return None
            c.execute("UPDATE questions SET status='answered_text',answered_at=%s WHERE id=%s", (now, q['id']))
            c.execute("UPDATE question_options SET status='void' WHERE question_id=%s AND status='unused'", (q['id'],))
            return encoded(q)

    def sweep_expired_questions(self, now: datetime | None = None):
        """Expire overdue questions; returns their cards so the buttons can be disabled."""
        now = now or utcnow()
        with self.repo.conn() as c:
            rows = c.execute("UPDATE questions SET status='expired' WHERE status IN ('open','awaiting_text') AND expires_at<=%s "
                             "RETURNING id,owner,chat,message_id,card_text,prompt", (now,)).fetchall()
            for r in rows:
                c.execute("UPDATE question_options SET status='void' WHERE question_id=%s AND status='unused'", (r['id'],))
            return encoded(rows)


class PollerLock:
    """Cross-process guard against two pollers for the same bot: a session-level Postgres
    advisory lock on a dedicated connection. Released automatically if the process dies."""

    def __init__(self, dsn: str, name: str = 'donna-telegram-poller'):
        self.dsn = dsn
        self.key = int.from_bytes(hashlib.sha256(name.encode()).digest()[:8], 'big', signed=True)
        self._conn = None

    def acquire(self) -> bool:
        if self._conn is not None:
            return True
        conn = psycopg.connect(self.dsn, autocommit=True)
        ok = conn.execute("SELECT pg_try_advisory_lock(%s)", (self.key,)).fetchone()[0]
        if not ok:
            conn.close()
            return False
        self._conn = conn
        return True

    def release(self):
        if self._conn is not None:
            try:
                self._conn.execute("SELECT pg_advisory_unlock(%s)", (self.key,))
            finally:
                self._conn.close()
                self._conn = None

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError('another poller holds the lock')
        return self

    def __exit__(self, *exc):
        self.release()
