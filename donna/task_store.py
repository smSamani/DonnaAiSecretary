"""Scope-local snapshots and atomic task reconciliation on the existing PostgreSQL database."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime,timedelta
from uuid import uuid4

from psycopg.types.json import Jsonb

from .choices import ClarificationRequest, ResolvedOption, resolve_options
from .outcome import Outcome
from .repository import Conflict, encoded
from .task_intents import MAX_OPEN, TurnPlan, reconcile_slots, zone_info
from .types import Action


@dataclass
class TaskView:
    records: dict
    targets: set | None
    question: dict | None
    raw_text: str
    source_time: datetime | None = None

    def for_model(self):
        keys = ('id', 'state', 'task', 'local_date', 'local_time', 'ambiguous_clock', 'zone',
                'question', 'approval_status', 'case_query')
        result = []
        for row in self.records.values():
            record = {k: row[k] for k in keys}
            missing = []
            if row['state'] == 'open':
                if not row['local_date']:
                    missing.append('date')
                if not row['local_time']:
                    missing.append('meridiem' if row['ambiguous_clock'] else 'time')
                if row['case_query'] and not row['case_id']:
                    missing.append('case')
            record.update(source_quote=row['source_quote'][:400], missing_slots=missing,
                          reply_target=self.targets is not None and row['id'] in self.targets)
            result.append(encoded(record))
        return result


class TaskStore:
    def __init__(self, repo, buttons=None, ttl=15):
        self.repo = repo
        self.buttons = buttons
        self.ttl = ttl

    def view(self, s, request, text, reply):
        args = (s.owner, s.chat)
        with self.repo.conn() as c:
            raw = c.execute("SELECT raw_text,created_at FROM tg_messages WHERE owner=%s AND chat=%s AND turn_request=%s "
                            "AND raw_text IS NOT NULL ORDER BY message_id", (*args, request)).fetchall()
            raw_text = '\n'.join(r['raw_text'] for r in raw) if raw else text
            saved = c.execute("SELECT created_at,content FROM turns WHERE owner=%s AND chat=%s AND message_id=%s AND role='user'",
                              (*args, request)).fetchone()
            if saved and saved['content'] != raw_text:
                raise Conflict('This message ID already belongs to different text.')
            source_time = raw[0]['created_at'] if raw else (saved and saved['created_at'])
            question = None
            targets = None
            if reply is not None:
                targets = set()
                link = c.execute("SELECT turn_request,ref_kind,ref_id FROM tg_messages WHERE owner=%s AND chat=%s "
                                 "AND message_id::text=%s", (*args, str(reply))).fetchone()
                origin = str(reply)
                if link:
                    origin = link['turn_request'] or origin
                    if link['ref_kind'] == 'task_turn':
                        origin = link['ref_id']
                    if link['ref_kind'] == 'approval':
                        targets.update(r['id'] for r in c.execute(
                            "SELECT id FROM task_intents WHERE owner=%s AND chat=%s AND approval_id=%s",
                            (*args, link['ref_id'])))
                    if link['ref_kind'] == 'question':
                        question = c.execute("SELECT q.*,o.value AS selected_value FROM questions q "
                                             "LEFT JOIN question_options o ON o.token=q.answer_option "
                                             "WHERE q.owner=%s AND q.chat=%s AND q.id=%s", (*args, link['ref_id'])).fetchone()
                        if question:
                            origin = question['request_id']
                receipt = c.execute("SELECT intent_ids FROM task_turns WHERE owner=%s AND chat=%s AND request_id=%s",
                                    (*args, origin)).fetchone()
                if receipt:
                    targets.update(receipt['intent_ids'])
            rows = c.execute("""WITH recent AS (
                SELECT id FROM task_intents WHERE owner=%s AND chat=%s AND state='proposed'
                ORDER BY updated_at DESC,id LIMIT 8)
                SELECT t.*,CASE WHEN a.status='pending' AND a.expires_at <= now() THEN 'expired'
                ELSE a.status END AS approval_status FROM task_intents t LEFT JOIN approvals a ON a.id=t.approval_id
                WHERE t.owner=%s AND t.chat=%s AND
                (t.state='open' OR t.id IN (SELECT id FROM recent) OR t.id=ANY(%s::uuid[]))
                ORDER BY t.updated_at,t.id""", (*args, *args, list(targets or []))).fetchall()
            return TaskView({r['id']: r for r in rows}, targets, question, raw_text, source_time)

    def replay(self, s, request, connection=None):
        if connection is None:
            with self.repo.conn() as c:
                return self.replay(s, request, c)
        row = connection.execute("SELECT * FROM task_turns WHERE owner=%s AND chat=%s AND request_id=%s",
                                 (s.owner, s.chat, request)).fetchone()
        if not row:
            return None
        props = connection.execute("SELECT id,status,action,preview,expires_at FROM approvals WHERE owner=%s AND chat=%s "
                                   "AND id=ANY(%s::uuid[]) AND status='pending' AND expires_at>now() ORDER BY created_at,id",
                                   (s.owner, s.chat, row['approval_ids'])).fetchall()
        question = row['question']
        if question and not connection.execute("SELECT 1 FROM questions WHERE id=%s AND status='open' AND expires_at>now()",
                                               (question['id'],)).fetchone():
            question = None
        # A historical receipt must never advertise a subsequently applied/withdrawn proposal as ready.
        reply = 'This message was already processed.'
        if props:
            reply += f' {len(props)} reminder(s) awaiting approval.'
        if not question:
            for draft in connection.execute("SELECT task,question FROM task_intents WHERE owner=%s AND chat=%s "
                                            "AND id=ANY(%s::uuid[]) AND state='open' ORDER BY updated_at,id",
                                            (s.owner, s.chat, row['intent_ids'])):
                reply += f"\n{draft['task']} — {draft['question']}"
        return Outcome(reply, encoded(props), question=question, task_request=request)

    @staticmethod
    def _lock_target(c, s, view, change):
        if not change.id:
            return {}
        args = (s.owner, s.chat)
        offered = view.records.get(change.id)
        if not offered or offered['task'] != change.target or (view.targets is not None and change.id not in view.targets):
            raise Conflict('That task does not belong to this reply. Which task did you mean?')
        prior = c.execute("SELECT * FROM task_intents WHERE owner=%s AND chat=%s AND id=%s FOR UPDATE",
                          (*args, change.id)).fetchone()
        if not prior or prior['version'] != offered['version'] or prior['state'] == 'cancelled':
            raise Conflict('This task changed. Please confirm the current task and time.')
        if view.question and view.question['task_intent_id'] == change.id and view.question['task_version'] != prior['version']:
            raise Conflict('That question refers to an older version of the task.')
        if prior['state'] == 'proposed':
            if change.op == 'answer':
                raise Conflict('That task already has an approval. Which unfinished task did you mean?')
            # The same row lock as approval decisions fences corrections against a concurrent Approve.
            withdrawn = c.execute("UPDATE approvals SET status='rejected' WHERE owner=%s AND chat=%s "
                                  "AND id=%s AND status IN ('pending','expired') RETURNING id",
                                  (*args, prior['approval_id'])).fetchone()
            if not withdrawn:
                raise Conflict('That approval was already decided. Please refer to the saved reminder.')
            c.execute("INSERT INTO audit(id,owner,chat,action_id,outcome,action_type) "
                      "VALUES(%s,%s,%s,%s,'rejected','create_reminder') ON CONFLICT DO NOTHING",
                      (uuid4(), *args, prior['approval_id']))
        return prior

    def open_tasks(self, s, request):
        with self.repo.conn() as c:
            rows = c.execute("SELECT id,task,local_date,zone,question FROM task_intents WHERE owner=%s AND chat=%s "
                             "AND state='open' ORDER BY updated_at,id LIMIT %s", (s.owner, s.chat, MAX_OPEN)).fetchall()
            if rows:
                c.execute("INSERT INTO task_turns(owner,chat,request_id,intent_ids,approval_ids,response) "
                          "VALUES(%s,%s,%s,%s::uuid[],%s::uuid[],'') ON CONFLICT DO NOTHING",
                          (s.owner, s.chat, request, [r['id'] for r in rows], []))
            return rows

    def apply(self, s, request, view, plan: TurnPlan, now, default_zone, case_ids):
        args = (s.owner, s.chat)
        plan.check_evidence(view.raw_text)
        with self.repo.conn() as c:
            # Serialize even concurrent first turns, for which no intent row exists to lock yet.
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (str(args),))
            replay = self.replay(s, request, c)
            if replay is not None:
                return replay
            proposals, touched, origins, cancelled = [], [], set(), []
            scheduling_notes=[]
            retired_approvals = []
            button = None
            for change in plan.changes:
                prior = self._lock_target(c, s, view, change)
                if prior.get('approval_id'):
                    retired_approvals.append(str(prior['approval_id']))
                tid = change.id or uuid4()
                origin = prior.get('source_request', request)
                touched.append(tid)
                origins.add(origin)
                if change.op == 'cancel':
                    c.execute("UPDATE task_intents SET state='cancelled', approval_id=NULL, question=NULL,"
                              "version=version+1,updated_at=now() WHERE id=%s", (tid,))
                    cancelled.append(prior['task'])
                    continue
                task = change.task or prior['task']
                day, clock, zone, due, question = reconcile_slots(change, prior, now, default_zone, view.source_time)
                hint = None if clock or 'time' in change.clear else change.ambiguous_clock or prior.get('ambiguous_clock')
                case_query = change.case_query or prior.get('case_query')
                case_id = case_ids.get(change.case_query) if change.case_query else prior.get('case_id')
                if case_query and not case_id:
                    due = None
                    question = f'Which job case matches {case_query}? Please give its company and role.'
                if not prior and c.execute(
                    "SELECT 1 FROM task_intents t LEFT JOIN approvals a ON a.id=t.approval_id WHERE t.owner=%s AND t.chat=%s "
                    "AND lower(t.task)=lower(%s) AND (t.state='open' OR (a.status='pending' AND a.expires_at>now() "
                    "AND t.local_date IS NOT DISTINCT FROM %s AND t.local_time IS NOT DISTINCT FROM %s AND t.zone=%s)) LIMIT 1",
                    (*args, task, day, clock, zone)).fetchone():
                    raise Conflict('That task already exists. Please identify the existing task or distinguish the new one.')
                pid = None
                if due is not None:
                    if c.execute("SELECT 1 FROM reminders WHERE owner=%s AND chat=%s AND status='pending' AND "
                                 "lower(task)=lower(%s) AND due=%s AND job_id IS NOT DISTINCT FROM %s LIMIT 1",
                                 (*args, task, due, case_id)).fetchone():
                        raise Conflict('That reminder is already scheduled. Please identify the new task or correction.')
                    nearby=c.execute("""SELECT task,due,'confirmed' AS kind FROM reminders WHERE owner=%s AND chat=%s AND status='pending' AND due BETWEEN %s AND %s
                        UNION ALL SELECT action->>'task',(action->>'due')::timestamptz,'tentative' FROM approvals WHERE owner=%s AND chat=%s
                        AND action->>'kind'='create_reminder' AND status='pending' AND expires_at>now() AND (action->>'due')::timestamptz BETWEEN %s AND %s
                        ORDER BY due LIMIT 10""",(*args,due-timedelta(minutes=30),due+timedelta(minutes=30),*args,due-timedelta(minutes=30),due+timedelta(minutes=30))).fetchall()
                    if nearby:
                        names=', '.join(f"{r['task']} ({r['due'].astimezone(zone_info(zone)):%H:%M}{'، در انتظار تأیید' if r['kind']=='tentative' and plan.language=='fa' else ', tentative' if r['kind']=='tentative' else ''})" for r in nearby)
                        later=due+timedelta(minutes=30)
                        for _ in range(8):
                            if not c.execute("""SELECT 1 FROM reminders WHERE owner=%s AND chat=%s AND status='pending' AND due BETWEEN %s AND %s
                                UNION ALL SELECT 1 FROM approvals WHERE owner=%s AND chat=%s AND action->>'kind'='create_reminder' AND status='pending'
                                AND expires_at>now() AND (action->>'due')::timestamptz BETWEEN %s AND %s LIMIT 1""",(*args,later-timedelta(minutes=29),later+timedelta(minutes=29),*args,later-timedelta(minutes=29),later+timedelta(minutes=29))).fetchone():break
                            later+=timedelta(minutes=30)
                        else:later=None
                        suggestion=f"؛ زمان پیشنهادی {later.astimezone(zone_info(zone)):%H:%M}" if later and plan.language=='fa' else f"; possible alternative {later.astimezone(zone_info(zone)):%H:%M}" if later else ''
                        scheduling_notes.append((f"⚠️ {task} نزدیک به {names} است{suggestion}. مدت کارها مشخص نیست؛ در صورت نیاز زمان را تغییر بده." if plan.language=='fa' else f"⚠️ {task} is close to {names}{suggestion}. Durations are unknown; you can request a time change."))
                    action = Action(kind='create_reminder', task=task, due=due, case_id=case_id)
                    prop = self.repo.stage_in_transaction(c, s, request, action)
                    if any(p['id'] == prop['id'] for p in proposals):
                        raise Conflict('Two tasks produced identical approval cards. Please distinguish the tasks.')
                    proposals.append(prop | {'action': action.payload()})
                    pid = prop['id']
                elif not question:
                    if hint:
                        question = {'fa': 'صبح یا بعدازظهر؟', 'finglish': 'Sobh ya bad az zohr?', 'en': 'AM or PM?'}[plan.language]
                    else:
                        question = {'fa': ('چه ساعتی؟' if day else 'چه روز و ساعتی؟'), 'finglish': ('Che saati?' if day else 'Che rooz o saati?'), 'en': ('What time?' if day else 'Which date and time?')}[plan.language]
                state = 'proposed' if pid else 'open'
                version = prior.get('version', 0) + 1
                c.execute("""INSERT INTO task_intents (id,owner,chat,source_request,source_quote,task,local_date,local_time,
                              ambiguous_clock,zone,case_id,case_query,question,version,state,approval_id)
                             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                             ON CONFLICT(id) DO UPDATE SET task=excluded.task,local_date=excluded.local_date,
                              local_time=excluded.local_time,ambiguous_clock=excluded.ambiguous_clock,zone=excluded.zone,case_id=excluded.case_id,case_query=excluded.case_query,question=excluded.question,
                              version=excluded.version,state=excluded.state,approval_id=excluded.approval_id,updated_at=now()""",
                          (tid, *args, origin, prior.get('source_quote', change.quote), task, day, clock, hint, zone,
                           case_id, case_query, question, version, state, pid))
                if self.buttons and not button and question and change.choices:
                    req = ClarificationRequest(question=f'{task} — {question}'[:400], kind='date_time',
                                               options=[{'value': dt.isoformat()} for dt in change.choices])
                    try:
                        options = resolve_options(req, tz='UTC', now=now, case_lookup=lambda _: None)
                        options = [ResolvedOption(o.kind, dt.astimezone(zone_info(zone)).strftime('%a %d %b, %H:%M %Z'), o.value)
                                   for o, dt in zip(options, change.choices)]
                        if day and any(dt.astimezone(zone_info(zone)).date() != day for dt in change.choices):
                            options = []
                    except ValueError:
                        options = []
                    if options:
                        button = tid, version, req, options

            opens = c.execute("SELECT id,source_request,task,question FROM task_intents WHERE owner=%s AND chat=%s "
                              "AND state='open' ORDER BY updated_at,id", args).fetchall()
            if len(opens) > MAX_OPEN:
                raise Conflict('Too many unfinished tasks. Please resolve or cancel an existing task and resend this message.')
            retired_questions = c.execute(
                "UPDATE questions SET status='superseded' WHERE owner=%s AND chat=%s AND status IN ('open','awaiting_text') "
                "AND task_intent_id=ANY(%s::uuid[]) RETURNING id,message_id,card_text,prompt", (*args, touched)).fetchall()
            if retired_questions:
                c.execute("UPDATE question_options SET status='void' WHERE question_id=ANY(%s::uuid[]) AND status='unused'",
                          ([q['id'] for q in retired_questions],))
            question = None
            if button:
                tid, version, req, options = button
                question = self.buttons.create_question(s, request, req.question, req.kind, options, True, self.ttl,
                                                        connection=c, task_binding=(tid, version))
            lines = []
            if proposals:
                n = len(proposals)
                lines.append({'fa': f'{n} یادآوری آمادهٔ تأیید است.', 'finglish': f'{n} reminder amade-ye taeede.',
                              'en': f'{n} separate reminder(s) ready for approval.'}[plan.language])
            for name in cancelled:
                lines.append({'fa':'لغو شد', 'finglish':'Laghv shod', 'en':'Cancelled'}[plan.language] + ' · ' + name)
            lines.extend(scheduling_notes)
            if plan.clarify:
                lines.append(plan.clarify)
            for row in opens:
                if row['source_request'] in origins or (plan.clarify and (view.targets is None or row['id'] in view.targets)):
                    if row['id'] not in touched:
                        touched.append(row['id'])
                    if not button or row['id'] != button[0]:
                        lines.append(f"{row['task']} — {row['question']}")
            reply = '\n'.join(lines)
            c.execute("INSERT INTO task_turns(owner,chat,request_id,intent_ids,approval_ids,response,question) "
                      "VALUES(%s,%s,%s,%s::uuid[],%s::uuid[],%s,%s)",
                      (*args, request, touched, [p['id'] for p in proposals], reply, Jsonb(question) if question else None))
            archived = '\n'.join(filter(None, [reply, question['prompt'] if question else None]))
            c.execute("INSERT INTO turns(owner,chat,message_id,role,content) VALUES(%s,%s,%s,'assistant',%s) ON CONFLICT DO NOTHING",
                      (*args, request, archived))
            return Outcome(reply, proposals, question=question, task_request=request,
                           retired_approvals=retired_approvals, retired_questions=encoded(retired_questions))
