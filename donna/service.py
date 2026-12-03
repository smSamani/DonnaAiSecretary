"""Transport-neutral orchestration. Approvals never depend on model output."""
from __future__ import annotations
import asyncio, logging
from zoneinfo import ZoneInfo
from datetime import datetime
from .types import Scope
from .repository import Conflict
from .outcome import Outcome

log=logging.getLogger('donna.service')
DATE_FIELDS={'applied_at','next_action_at'}

class Service:
    def __init__(self,repo,retriever,runtime,timezone='Europe/Istanbul'):
        self.repo,self.retriever,self.runtime,self.timezone=repo,retriever,runtime,timezone
        self.locks={}
    def lock(self,s):return self.locks.setdefault((s.owner,s.chat),asyncio.Lock())
    async def message(self,s,request_id,text,reply_to=None):
        async with self.lock(s):
            try:return await self.runtime.reply(s,request_id,text,reply_to)
            except Conflict as e:return str(e),[],None
            except Exception as e:
                log.warning('Request failed (%s)',type(e).__name__)
                pending=await asyncio.to_thread(self.repo.pending,s)
                return 'I could not finish this request. I have not changed your cases.',pending,None
    async def respond(self,s,request_id,text,reply_to=None)->Outcome:
        """Typed variant of message(): returns an Outcome (reply text, staged proposals, case,
        optional persisted clarification question). Runtimes that only implement the legacy
        reply() tuple are supported. Failure never stages or applies anything."""
        async with self.lock(s):
            try:
                fn=getattr(self.runtime,'reply_ex',None)
                if fn:return await fn(s,request_id,text,reply_to)
                reply,props,case=await self.runtime.reply(s,request_id,text,reply_to)
                return Outcome(reply,list(props or []),case)
            except Conflict as e:return Outcome(str(e))
            except Exception as e:
                log.warning('Request failed (%s)',type(e).__name__)
                return Outcome('I could not finish this request. I have not changed your cases. Use /pending to review open proposals.')
    async def decide(self,s,approval_id,approve,destructive=False,serialize=True):
        """serialize=False skips the per-chat lock (which a running model turn can hold for a long
        time) so approval taps stay prompt; the row lock inside Repository.decision still makes the
        decision atomic and idempotent."""
        if not serialize:
            return await asyncio.to_thread(self.repo.decision,s,approval_id,approve,destructive)
        async with self.lock(s):
            return await asyncio.to_thread(self.repo.decision,s,approval_id,approve,destructive)
    async def index(self,s):
        async with self.lock(s):
            try:return await self.retriever.index(s)
            except Exception as e:
                log.warning('Indexing failed (%s); chunks stay unembedded until the next successful run',type(e).__name__)
                return 0
    def _when(self,v):
        try:return datetime.fromisoformat(str(v)).astimezone(ZoneInfo(self.timezone)).strftime('%Y-%m-%d %H:%M %Z')
        except ValueError:return str(v)
    def _val(self,field,v):
        if v is None or v==[]:return '(none)'
        if isinstance(v,list):return '; '.join(map(str,v))
        return self._when(v) if field in DATE_FIELDS else str(v)
    def card(self,proposal):
        """Review card built from the server-side preview stored at stage time (target looked up in the
        database, edits computed from the stored payload), not from model-supplied text."""
        pv=proposal.get('preview')
        if not pv:return self._basic_card(proposal)
        lines=[pv['title']]
        t=pv.get('target')
        if t:
            if t['type']=='case':lines.append(f"Case: {t['label']} (status: {t['status']}, version {t['version']})")
            elif t['type']=='reminder':
                lines.append(f"Reminder: {t['task']} (due {self._when(t['due'])})")
                if t.get('case'):lines.append(f"For case: {t['case']}")
            elif t['type']=='reminders':
                lines.append(f"Scope: {t['scope']}")
                lines.append(f"Reminders affected: {t['count']}")
                for r in t['sample']:lines.append(f"- {r['task']} (due {self._when(r['due'])})")
                if t['count']>len(t['sample']):lines.append(f"- … and {t['count']-len(t['sample'])} more")
        if pv.get('fields'):
            lines.append('New case details:')
            for f in pv['fields']:lines.append(f"  {f['label']}: {self._val(f['field'],f['value'])}")
        if pv.get('changes'):
            lines.append('Changes:')
            for ch in pv['changes']:
                if ch.get('added') is not None:lines.append(f"- {ch['label']}: add {'; '.join(ch['added'])}")
                elif ch.get('cleared'):lines.append(f"- {ch['label']}: {self._val(ch['field'],ch['before'])} → (cleared)")
                else:lines.append(f"- {ch['label']}: {self._val(ch['field'],ch['before'])} → {self._val(ch['field'],ch['after'])}")
        if pv.get('task'):lines.append(f"Task: {pv['task']}")
        if pv.get('due'):
            d=pv['due']
            lines.append(f"Due: {self._when(d['before'])} → {self._when(d['after'])}" if d.get('before') else f"Due: {self._when(d['after'])}")
        if pv.get('note'):lines.append(f"Note: {pv['note']}")
        for e in pv.get('effects',[]):lines.append(f"Effect: {e}")
        for w in pv.get('warnings',[]):lines.append(f"Warning: {w}")
        if proposal.get('expires_at'):lines.append(f"Expires: {self._when(proposal['expires_at'])}")
        return '\n'.join(lines)
    def _basic_card(self,proposal):
        # Fallback for approvals without a stored preview. Such approvals cannot be approved (see Repository.decision).
        a=proposal['action']; lines=[a['kind'].replace('_',' ').title(),'(No stored review details; this request cannot be approved. Ask again.)']
        if a.get('case_id'): lines.append(f"Case: {a['case_id']}")
        return '\n'.join(lines)
