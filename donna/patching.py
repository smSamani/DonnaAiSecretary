"""Pure update-merge logic. Used both to build the review card and to apply the change,
so the card shows exactly what the writer will do."""
from __future__ import annotations

LIST_FIELDS=('requirements','strengths','gaps','aliases')

def dedupe(items):
    seen=set();out=[]
    for x in items:
        k=(x or '').strip()
        if k and k.casefold() not in seen:
            seen.add(k.casefold());out.append(k)
    return out

def merge_update(job,patch,status=None):
    """job: dict with company, role, status, details. patch: ApplicationPatch|None.
    Returns new details/company/role/status and a list of real changes.
    Never resets status or list fields that the patch does not mention."""
    d=dict(job.get('details') or {})
    company,role,old_status=job['company'],job['role'],job['status']
    ch=patch.changes() if patch is not None else {}
    clear=list(ch.pop('clear_fields',[]))
    patched_status=ch.pop('status',None)
    new_status=status or patched_status or old_status
    changes=[]
    for k,v in ch.items():
        if k in LIST_FIELDS:
            old=list(d.get(k) or []);new=dedupe(old+v);added=[x for x in new if x not in old]
            if not added:continue
            d[k]=new;changes.append({'field':k,'before':old,'after':new,'added':added})
        else:
            before=company if k=='company' else role if k=='role' else d.get(k)
            if before==v:continue
            if k=='company':company=v
            elif k=='role':role=v
            d[k]=v;changes.append({'field':k,'before':before,'after':v})
    for k in clear:
        before=role if k=='role' else d.get(k)
        if before in (None,'',[]):continue
        if k=='role':role=None
        d.pop(k,None);changes.append({'field':k,'before':before,'after':None,'cleared':True})
    if new_status!=old_status:changes.insert(0,{'field':'status','before':old_status,'after':new_status})
    d['status']=new_status;d['company']=company
    if role is not None:d['role']=role
    return {'details':d,'company':company,'role':role,'status':new_status,'changes':changes}
