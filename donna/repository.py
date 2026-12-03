from __future__ import annotations
import hashlib,json
from uuid import uuid4
from pathlib import Path
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from .types import Scope,Action
from .text import normalize,chunk_text,chunk_header,label
from .patching import merge_update
from .preview import build_preview

class Conflict(Exception): pass

def encoded(x):
    return json.loads(json.dumps(x,default=str))

def fingerprint_of(payload):
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()

class Repository:
    def __init__(self,dsn): self.dsn=dsn
    def conn(self): return psycopg.connect(self.dsn,row_factory=dict_row)
    def initialize(self):
        with self.conn() as c: c.execute(Path(__file__).with_name('schema.sql').read_text())
        self.backfill_content_norm()
    def backfill_content_norm(self,batch=500):
        """Fill the normalized lexical column for chunks written before it existed. Maintenance only."""
        total=0
        with self.conn() as c:
            while True:
                rows=c.execute("SELECT id,content FROM chunks WHERE content_norm IS NULL LIMIT %s",(batch,)).fetchall()
                if not rows:break
                for r in rows:c.execute("UPDATE chunks SET content_norm=%s WHERE id=%s",(normalize(r['content']),r['id']))
                total+=len(rows)
        return total
    @staticmethod
    def scope(s): return (s.owner,s.chat)
    def _job(self,c,s,id,lock=False):
        row=c.execute("SELECT * FROM jobs WHERE owner=%s AND chat=%s AND id=%s AND deleted_at IS NULL"+(" FOR UPDATE" if lock else ""),(*self.scope(s),id)).fetchone()
        if not row: raise Conflict('Case not found')
        return row
    def get_case(self,s,id):
        with self.conn() as c:
            j=self._job(c,s,id)
            j['events']=c.execute("SELECT id,kind,summary,created_at FROM events WHERE owner=%s AND chat=%s AND job_id=%s ORDER BY created_at DESC LIMIT 30",(*self.scope(s),id)).fetchall()
            return encoded(j)
    def inventory(self,s,status=None):
        with self.conn() as c:
            return encoded(c.execute("SELECT id,company,role,status,version,updated_at FROM jobs WHERE owner=%s AND chat=%s AND deleted_at IS NULL AND (%s::text IS NULL OR status=%s) ORDER BY updated_at DESC LIMIT 50",(*self.scope(s),status,status)).fetchall())
    def reminders(self,s):
        """Pending reminders. `notice_state` distinguishes due-but-unsent (None/scheduled) from
        notified, acknowledged, snoozed, exhausted and failed; `status` stays the business status."""
        with self.conn() as c:
            return encoded(c.execute("SELECT r.id,r.job_id,r.task,r.due,r.status,r.version,n.state AS notice_state,n.sent_count FROM reminders r LEFT JOIN reminder_notices n ON n.reminder_id=r.id WHERE r.owner=%s AND r.chat=%s AND r.status='pending' ORDER BY r.due LIMIT 50",self.scope(s)).fetchall())
    def record_turn(self,s,message_id,role,content,case_id=None):
        with self.conn() as c:
            c.execute("INSERT INTO turns(owner,chat,message_id,role,content,case_id) VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",(*self.scope(s),message_id,role,content,case_id))
    def recent(self,s):
        with self.conn() as c:
            return encoded(list(reversed(c.execute("SELECT message_id,role,content,case_id FROM turns WHERE owner=%s AND chat=%s ORDER BY created_at DESC LIMIT 12",self.scope(s)).fetchall())))
    def active_case(self,s,ttl_minutes=30,max_turns=6):
        """Implicit 'current case' for vague references. Bounded: only among the last
        `max_turns` turns AND newer than `ttl_minutes`, and the case must still exist."""
        with self.conn() as c:
            row=c.execute("""SELECT t.case_id FROM (SELECT case_id,created_at FROM turns WHERE owner=%s AND chat=%s ORDER BY created_at DESC LIMIT %s) t
              JOIN jobs j ON j.id=t.case_id AND j.owner=%s AND j.chat=%s AND j.deleted_at IS NULL
              WHERE t.case_id IS NOT NULL AND t.created_at>now()-make_interval(mins=>%s::int)
              ORDER BY t.created_at DESC LIMIT 1""",(*self.scope(s),max_turns,*self.scope(s),ttl_minutes)).fetchone()
            return str(row['case_id']) if row else None
    def reply_case(self,s,msg):
        if not msg:return None
        with self.conn() as c:
            row=c.execute("SELECT case_id FROM turns JOIN jobs ON jobs.id=turns.case_id AND jobs.owner=turns.owner AND jobs.chat=turns.chat WHERE turns.owner=%s AND turns.chat=%s AND message_id=%s AND deleted_at IS NULL ORDER BY turns.created_at DESC LIMIT 1",(*self.scope(s),msg)).fetchone()
            return str(row['case_id']) if row else None
    def offer_candidates(self,s,request_id,ids):
        """Remember which cases were offered as ambiguous candidates (for a later, explicit selection)."""
        with self.conn() as c:
            for i in ids:
                c.execute("INSERT INTO candidates(owner,chat,case_id,request_id) VALUES(%s,%s,%s,%s) ON CONFLICT(owner,chat,case_id) DO UPDATE SET request_id=EXCLUDED.request_id,offered_at=now()",(*self.scope(s),i,request_id))
    def selectable(self,s,request_id,case_id,ttl_minutes=30):
        """A candidate may be selected only if it was offered in an EARLIER request (so a user
        message sits in between) and the offer is still fresh."""
        with self.conn() as c:
            row=c.execute("""SELECT j.id,j.company,j.role,j.status,j.version,j.created_at FROM candidates k
              JOIN jobs j ON j.id=k.case_id AND j.owner=k.owner AND j.chat=k.chat
              WHERE k.owner=%s AND k.chat=%s AND k.case_id=%s AND j.deleted_at IS NULL AND k.request_id<>%s
              AND k.offered_at>now()-make_interval(mins=>%s::int)""",(*self.scope(s),case_id,request_id,ttl_minutes)).fetchone()
            return encoded(row) if row else None
    def stage(self,s,request_id,action:Action,inferred=False):
        with self.conn() as c:
            return self.stage_in_transaction(c,s,request_id,action,inferred)

    def stage_in_transaction(self,c,s,request_id,action:Action,inferred=False):
        payload=action.payload()
        fingerprint=fingerprint_of(payload)
        # resolve ownership, optimistic version and the human-readable target before showing the card
        case=reminder=reminders=duplicate=None;pending_for_case=0
        if action.case_id:
            case=self._job(c,s,action.case_id)
            if action.kind in {'update_case','close_case','delete_case'} and case['version']!=action.expected_version: raise Conflict('Case changed; look up again')
        if action.reminder_id:
            reminder=c.execute("""SELECT r.id,r.task,r.due,r.status,r.version,r.job_id,j.company,j.role FROM reminders r
              LEFT JOIN jobs j ON j.id=r.job_id AND j.owner=r.owner AND j.chat=r.chat AND j.deleted_at IS NULL
              WHERE r.owner=%s AND r.chat=%s AND r.id=%s""",(*self.scope(s),action.reminder_id)).fetchone()
            if not reminder or reminder['version']!=action.expected_version: raise Conflict('Reminder changed; look up again')
            if reminder['status']!='pending': raise Conflict('Reminder is no longer pending')
        if action.due and action.due<=datetime.now(timezone.utc): raise Conflict('Reminder must be in future')
        if action.kind=='create_case':
            ap=action.application
            dup=c.execute("SELECT created_at FROM jobs WHERE owner=%s AND chat=%s AND deleted_at IS NULL AND lower(btrim(company))=lower(btrim(%s)) AND lower(btrim(coalesce(role,'')))=lower(btrim(%s)) ORDER BY created_at LIMIT 1",(*self.scope(s),ap.company,ap.role or '')).fetchone()
            duplicate=dup['created_at'] if dup else None
        if action.kind=='update_case':
            m=merge_update(case,action.application_patch,action.status)
            if not m['changes'] and not action.note: raise Conflict('Update would not change anything')
        if action.kind=='delete_case':
            pending_for_case=c.execute("SELECT count(*) n FROM reminders WHERE owner=%s AND chat=%s AND job_id=%s AND status='pending'",(*self.scope(s),action.case_id)).fetchone()['n']
        if action.kind=='clear_reminders':
            where="owner=%s AND chat=%s AND status='pending' AND (%s::uuid IS NULL OR job_id=%s)"
            args=(*self.scope(s),action.case_id,action.case_id)
            n=c.execute("SELECT count(*) n FROM reminders WHERE "+where,args).fetchone()['n']
            if not n: raise Conflict('No pending reminders to clear')
            reminders={'count':n,'sample':c.execute("SELECT task,due FROM reminders WHERE "+where+" ORDER BY due LIMIT 5",args).fetchall()}
        preview=encoded(build_preview(action,case,reminder,reminders,pending_for_case,duplicate,inferred))
        row=c.execute("INSERT INTO approvals(id,owner,chat,request_id,fingerprint,action,preview) VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(owner,chat,request_id,fingerprint) DO UPDATE SET fingerprint=EXCLUDED.fingerprint,preview=coalesce(approvals.preview,EXCLUDED.preview) RETURNING id,status,expires_at,preview", (uuid4(),*self.scope(s),request_id,fingerprint,Jsonb(payload),Jsonb(preview))).fetchone()
        return encoded(row)
    def pending(self,s):
        # 'confirming' (destructive, first confirmation given) stays recoverable via /pending.
        with self.conn() as c:
            return encoded(c.execute("SELECT id,action,status,preview,expires_at FROM approvals WHERE owner=%s AND chat=%s AND status IN ('pending','confirming') AND expires_at>now() ORDER BY created_at DESC LIMIT 10",self.scope(s)).fetchall())
    def get_approval(self,s,id):
        """Scoped single-approval lookup (card rendering after a decision). None if not found/foreign."""
        with self.conn() as c:
            row=c.execute("SELECT id,action,status,preview,expires_at,result FROM approvals WHERE owner=%s AND chat=%s AND id=%s",(*self.scope(s),id)).fetchone()
            return encoded(row) if row else None
    def decision(self,s,id,approve,confirm_destructive=False):
        with self.conn() as c:
            row=c.execute("SELECT * FROM approvals WHERE owner=%s AND chat=%s AND id=%s FOR UPDATE",(*self.scope(s),id)).fetchone()
            if not row: raise Conflict('Approval not found')
            if row['status'] not in ('pending','confirming'): return encoded({'status':row['status'],'result':row['result']})
            a=Action.model_validate(row['action'])
            if row['expires_at']<datetime.now(timezone.utc):
                status,result='expired',{}
            elif not approve: status,result='rejected',{}
            elif row['preview'] is None: raise Conflict('This approval has no stored review card; ask for the change again')
            elif fingerprint_of(row['action'])!=row['fingerprint']: raise Conflict('Approval record failed its integrity check')
            elif a.kind in ('delete_case','clear_reminders') and not confirm_destructive:
                c.execute("UPDATE approvals SET status='confirming' WHERE owner=%s AND chat=%s AND id=%s",(*self.scope(s),id))
                return {'status':'confirming'}
            elif confirm_destructive and row['status']!='confirming': raise Conflict('First confirmation required')
            else:
                # Savepoint: record conflict without partially applying the action.
                try:
                    with c.transaction(): result=self._apply(c,s,a)
                    status='applied'
                except Conflict as e: status,result='conflict',{'error':str(e)}
            c.execute("UPDATE approvals SET status=%s,result=%s WHERE owner=%s AND chat=%s AND id=%s",(status,Jsonb(encoded(result)),*self.scope(s),id))
            c.execute("INSERT INTO audit(id,owner,chat,action_id,outcome,action_type,target_id) VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",(uuid4(),*self.scope(s),id,status,a.kind,a.case_id or a.reminder_id or result.get('case_id')))
            return encoded({'status':status,'result':result})
    def _chunk(self,c,s,job,source,kind,content,stamp=None):
        """Paragraph-aware chunks, each prefixed with 'Company – Role – kind – date' and stored with a
        normalized copy for lexical search. Upsert by ordinal: unchanged text keeps its embedding."""
        text=content.strip()
        if not text:return
        header=chunk_header(job['company'],job['role'],kind,stamp)
        pieces=chunk_text(text)
        for i,piece in enumerate(pieces):
            body=f"{header}\n{piece}"
            c.execute("""INSERT INTO chunks(id,owner,chat,job_id,source_id,source_kind,ordinal,content,content_norm) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)
              ON CONFLICT(owner,chat,source_id,ordinal) DO UPDATE SET content=EXCLUDED.content,content_norm=EXCLUDED.content_norm,embedding=NULL,embedding_model=NULL
              WHERE chunks.content<>EXCLUDED.content""",(uuid4(),*self.scope(s),job['id'],source,kind,i,body,normalize(body)))
        c.execute("DELETE FROM chunks WHERE owner=%s AND chat=%s AND source_id=%s AND ordinal>=%s",(*self.scope(s),source,len(pieces)))
    def _snapshot(self,c,s,j):
        # Current-state chunks are upserted in place (unchanged text is not re-embedded); event evidence is retained.
        d=j['details']
        fields=[f"Company: {j['company']}",f"Role: {j['role'] or ''}",f"Status: {j['status']}"]
        for k in ('location','work_mode','requirements','strengths','gaps','summary','fit_summary','next_action','next_action_at','applied_at','source_url','contact_name','contact_role','aliases'):
            v=d.get(k)
            if v:fields.append(f"{label(k)}: {'; '.join(v) if isinstance(v,list) else v}")
        self._chunk(c,s,j,j['id'],'case','\n'.join(fields))
    def _aliases(self,c,s,jid,names):
        for alias in names:
            alias=(alias or '').strip()
            if alias:c.execute("INSERT INTO aliases(owner,chat,job_id,alias) VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING",(*self.scope(s),jid,alias))
    def _apply(self,c,s,a):
        if a.kind=='create_case':
            ap=a.application; jid=uuid4()
            details=ap.model_dump(mode='json',exclude_none=True)
            j=c.execute("INSERT INTO jobs(id,owner,chat,company,role,status,details) VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING *",(jid,*self.scope(s),ap.company,ap.role,ap.status,Jsonb(details))).fetchone()
            self._aliases(c,s,jid,{ap.company,*ap.aliases})
            self._snapshot(c,s,j)
            return {'case_id':jid}
        if a.kind in ('update_case','close_case','delete_case'):
            j=self._job(c,s,a.case_id,True)
            if j['version']!=a.expected_version: raise Conflict('Case has changed since approval')
            if a.kind=='delete_case':
                c.execute("UPDATE jobs SET deleted_at=now(),version=version+1 WHERE owner=%s AND chat=%s AND id=%s",(*self.scope(s),a.case_id))
                c.execute("UPDATE reminders SET status='cancelled',version=version+1 WHERE owner=%s AND chat=%s AND job_id=%s AND status='pending'",(*self.scope(s),a.case_id))
                return {'case_id':a.case_id,'deleted':True}
            patch=a.application_patch if a.kind=='update_case' else None
            m=merge_update(j,patch,'closed' if a.kind=='close_case' else a.status)
            if a.kind=='update_case' and not m['changes'] and not a.note: raise Conflict('Update would not change anything')
            if patch is not None:
                ch=patch.changes()
                names=list(ch.get('aliases') or [])
                if 'company' in ch:names.append(ch['company'])
                self._aliases(c,s,a.case_id,names)
            j=c.execute("UPDATE jobs SET status=%s,details=%s,company=%s,role=%s,version=version+1,updated_at=now() WHERE owner=%s AND chat=%s AND id=%s RETURNING *",(m['status'],Jsonb(m['details']),m['company'],m['role'],*self.scope(s),a.case_id)).fetchone()
            eid=uuid4()
            note=a.note or ('Case closed' if a.kind=='close_case' else 'Updated case: '+', '.join(x['field'].replace('_',' ') for x in m['changes']))
            kind=a.event_kind or ('status_change' if m['changes'] and m['changes'][0]['field']=='status' or a.kind=='close_case' else 'note')
            c.execute("INSERT INTO events(id,owner,chat,job_id,kind,summary) VALUES(%s,%s,%s,%s,%s,%s)",(eid,*self.scope(s),a.case_id,kind,note))
            self._chunk(c,s,j,eid,'event',note,datetime.now(timezone.utc).date().isoformat())
            self._snapshot(c,s,j)
            return {'case_id':a.case_id,'version':j['version']}
        if a.kind=='create_reminder':
            if a.due<=datetime.now(timezone.utc): raise Conflict('Reminder is no longer future')
            if a.case_id:self._job(c,s,a.case_id,True)
            rid=uuid4()
            c.execute("INSERT INTO reminders(id,owner,chat,job_id,task,due) VALUES(%s,%s,%s,%s,%s,%s)",(rid,*self.scope(s),a.case_id,a.task,a.due))
            return {'reminder_id':rid,'case_id':a.case_id}
        if a.kind=='clear_reminders':
            if a.case_id:self._job(c,s,a.case_id,True)
            count=c.execute("UPDATE reminders SET status='cancelled',version=version+1 WHERE owner=%s AND chat=%s AND status='pending' AND (%s::uuid IS NULL OR job_id=%s)",(*self.scope(s),a.case_id,a.case_id)).rowcount
            return {'cancelled':count}
        r=c.execute("SELECT * FROM reminders WHERE owner=%s AND chat=%s AND id=%s FOR UPDATE",(*self.scope(s),a.reminder_id)).fetchone()
        if not r or r['version']!=a.expected_version or r['status']!='pending': raise Conflict('Reminder changed')
        if a.kind=='reschedule_reminder':
            if a.due<=datetime.now(timezone.utc): raise Conflict('Reminder is no longer future')
            c.execute("UPDATE reminders SET due=%s,version=version+1,delivered_at=NULL,lease_until=NULL,attempts=0 WHERE owner=%s AND chat=%s AND id=%s",(a.due,*self.scope(s),a.reminder_id))
            # A new due time starts a fresh notification cycle (the old card stays until the next send replaces it).
            c.execute("UPDATE reminder_notices SET state='scheduled',intent=NULL,sent_count=0,attempts=0,snooze_count=0,next_at=NULL,snoozed_until=NULL,lease_until=NULL,acknowledged_at=NULL,ack_action=NULL,cycle=cycle+1,revision=revision+1,updated_at=now() WHERE owner=%s AND chat=%s AND reminder_id=%s",(*self.scope(s),a.reminder_id))
        else:
            c.execute("UPDATE reminders SET version=version+1,status=%s WHERE owner=%s AND chat=%s AND id=%s",('completed' if a.kind=='complete_reminder' else 'cancelled',*self.scope(s),a.reminder_id))
        return {'reminder_id':a.reminder_id}
    def reserve_budget(self,amount,limit,tz=None):
        """Reserve `amount` USD against the day's limit; returns the budget day used (user's
        timezone when `tz` is given, else the database server's date). `budget.reserved` is
        committed spend plus outstanding reservations."""
        day=datetime.now(ZoneInfo(tz)).date() if tz else None
        with self.conn() as c:
            if day is None:day=c.execute("SELECT current_date d").fetchone()['d']
            c.execute("INSERT INTO budget(day) VALUES(%s) ON CONFLICT DO NOTHING",(day,))
            row=c.execute("UPDATE budget SET reserved=reserved+%s::numeric WHERE day=%s AND reserved+%s::numeric<=%s::numeric RETURNING reserved",(amount,day,amount,limit)).fetchone()
            if not row: raise Conflict('Daily API budget exhausted')
        return day
    def settle_budget(self,day,reserved,actual):
        """Replace a reservation with measured spend (actual=0 refunds it). actual=None means the
        spend is unknown (failed call or unreported usage): the reservation is KEPT as spent and
        also recorded in unknown_spend so it stays visible."""
        with self.conn() as c:
            if actual is None:
                c.execute("UPDATE budget SET unknown_spend=unknown_spend+%s::numeric WHERE day=%s",(reserved,day))
            else:
                c.execute("UPDATE budget SET reserved=greatest(reserved-%s::numeric+%s::numeric,0),settled=settled+%s::numeric WHERE day=%s",(reserved,actual,actual,day))
    def claim_due(self):
        with self.conn() as c:
            return c.execute("""WITH x AS (SELECT id FROM reminders WHERE status='pending' AND delivered_at IS NULL AND due<=now() AND (lease_until IS NULL OR lease_until<=now()) ORDER BY due FOR UPDATE SKIP LOCKED LIMIT 10)
              UPDATE reminders r SET lease_until=now()+interval '5 minutes',attempts=attempts+1 FROM x WHERE r.id=x.id RETURNING r.*""").fetchall()
    def mark_delivered(self,row):
        with self.conn() as c:c.execute("UPDATE reminders SET delivered_at=now(),lease_until=NULL WHERE owner=%s AND chat=%s AND id=%s AND version=%s AND status='pending' AND delivered_at IS NULL",(row['owner'],row['chat'],row['id'],row['version']))
