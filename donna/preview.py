"""Server-built review preview. Built at stage time from database rows plus the stored
action payload, never from model-written text. Pure and JSON-safe."""
from __future__ import annotations
from datetime import datetime
from .patching import merge_update
from .text import label

def iso(v):
    if isinstance(v,datetime):return v.isoformat()
    return None if v is None else str(v)

def case_label(company,role):
    return f"{company} – {role}" if role else f"{company} – (no role)"

def build_preview(action,case=None,reminder=None,reminders=None,pending_for_case=0,duplicate=None,inferred=False):
    """case: job row; reminder: reminder row (+company/role of its case); reminders: {'count','sample'}
    for clear_reminders; pending_for_case: pending reminders a delete would cancel;
    duplicate: created_at of an existing case with the same company+role."""
    k=action.kind
    p={'kind':k,'title':label(k),'warnings':[],'effects':[]}
    if case is not None:
        p['target']={'type':'case','company':case['company'],'role':case['role'],'status':case['status'],'version':case['version'],'label':case_label(case['company'],case['role'])}
    if k=='create_case':
        ap=action.application.model_dump(mode='json',exclude_none=True)
        p['fields']=[{'label':label(x),'field':x,'value':v} for x,v in ap.items() if v not in ('',[])]
        if duplicate:p['warnings'].append(f"A case with the same company and role already exists (created {iso(duplicate)[:10]}). Approve only if this is a separate application.")
    elif k=='update_case':
        m=merge_update(case,action.application_patch,action.status)
        p['changes']=[{'label':label(c['field']),'field':c['field'],'before':c['before'],'after':c['after'],'added':c.get('added'),'cleared':c.get('cleared',False)} for c in m['changes']]
        if action.note:p['note']=action.note
        if action.event_kind:p['event_kind']=action.event_kind
    elif k=='close_case':
        p['effects'].append(f"Status: {case['status']} → closed")
        if action.note:p['note']=action.note
    elif k=='delete_case':
        p['effects'].append('Hides this case from lists and search')
        if pending_for_case:p['effects'].append(f"Cancels {pending_for_case} pending reminder(s) for this case")
    elif k=='create_reminder':
        p['task']=action.task;p['due']={'before':None,'after':iso(action.due)}
    elif k in ('complete_reminder','cancel_reminder','reschedule_reminder'):
        for_case=case_label(reminder['company'],reminder['role']) if reminder.get('company') else None
        p['target']={'type':'reminder','task':reminder['task'],'due':iso(reminder['due']),'status':reminder['status'],'version':reminder['version'],'case':for_case,'label':reminder['task']}
        if k=='reschedule_reminder':p['due']={'before':iso(reminder['due']),'after':iso(action.due)}
    elif k=='clear_reminders':
        scope=f"pending reminders for {case_label(case['company'],case['role'])}" if case is not None else 'ALL pending reminders'
        p['target']={'type':'reminders','scope':scope,'count':reminders['count'],'sample':[{'task':r['task'],'due':iso(r['due'])} for r in reminders['sample']],'label':scope}
        p['effects'].append(f"Cancels {reminders['count']} reminder(s)")
    if inferred:p['warnings'].append('This case was inferred from the recent conversation, not named explicitly. Check the company and role above before approving.')
    return p
