"""Context-augmented conversation input; transport identifiers never become model instructions.
Explicit reply anchors outrank recent implicit conversation state. History remains untrusted data."""
from __future__ import annotations
from datetime import datetime
from zoneinfo import ZoneInfo
from .repository import encoded,Conflict
from .knowledge_context import linked_context

MAX_HISTORY_CHARS=12000
MAX_ANCHOR_CHARS=2400

def _turn(repo,scope,message_id):
    if not message_id:return None
    with repo.conn() as c:
        rows=c.execute("""SELECT role,content,case_id,created_at FROM turns
              WHERE owner=%s AND chat=%s AND message_id=%s
              ORDER BY CASE WHEN role='user' THEN 0 ELSE 1 END,created_at DESC""",(*repo.scope(scope),str(message_id))).fetchall()
    if not rows:return None
    row=encoded(rows[0]);row['truncated']=len(row['content'])>MAX_ANCHOR_CHARS;row['message_id']=str(message_id);row['content']=row['content'][:MAX_ANCHOR_CHARS]
    return row

def _case(repo,scope,jid):
    if not jid:return None
    try:
        row=repo.get_case(scope,jid)
        return {k:row.get(k) for k in ('id','company','role','status','version')}
    except Conflict:return None

def build_context(repo,scope,text,reply_to=None,timezone='Europe/Istanbul',ttl_minutes=30):
    recent=repo.recent(scope)
    history=[];size=0
    for t in reversed(recent):
        content=(t.get('content') or '')[:2000]
        if size+len(content)>MAX_HISTORY_CHARS:break
        history.append({'role':t['role'],'content':content,'case_id':t.get('case_id'),'message_id':t.get('message_id'),'truncated':len(t.get('content') or '')>len(content)});size+=len(content)
    history.reverse()
    anchor=_turn(repo,scope,reply_to)
    if reply_to is not None:
        # If an explicit anchor has no linked case, never infer a different recent case.
        active=anchor.get('case_id') if anchor else None
        if not active:active=repo.reply_case(scope,str(reply_to))
    else:
        active=repo.active_case(scope,ttl_minutes)
    current=_case(repo,scope,active)
    return {
        'local_now':datetime.now(ZoneInfo(timezone)).isoformat(),
        'timezone':timezone,
        'explicit_reply':anchor,
        'explicit_reply_available':bool(anchor) if reply_to is not None else None,
        'relevant_case':current,
        'linked_knowledge':linked_context(repo,scope,current['id'] if current else None),
        'history_is_excerpt':True,
        'recent_history':history,
        'current_user_text':text,
        'context_rule':'The explicit reply is the primary conversational anchor; unrelated recent history is only background. If context is missing or ambiguous, clarify; never infer an unrelated case.',
    },(str(current['id']) if current else None)
