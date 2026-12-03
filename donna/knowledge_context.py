"""Bounded, evidence-linked graph projection from authoritative relational state.

No inferred relationships are persisted. The full underlying record remains retrievable.
People are scoped to their case, not merged on name alone. No graph service required.
"""
from .repository import encoded

def linked_context(repo,scope,case_id,limit=8):
    if not case_id:
        return {"nodes":[],"edges":[],"omitted":{}}
    params=(*repo.scope(scope),case_id)
    with repo.conn() as conn:
        case=conn.execute("""SELECT id,company,role,status,version,details,updated_at FROM jobs
          WHERE owner=%s AND chat=%s AND id=%s AND deleted_at IS NULL""",params).fetchone()
        if not case:return {"nodes":[],"edges":[],"omitted":{}}
        events=conn.execute("""SELECT id,kind,summary,created_at FROM events
          WHERE owner=%s AND chat=%s AND job_id=%s ORDER BY created_at DESC,id LIMIT %s""",(*params,limit+1)).fetchall()
        reminders=conn.execute("""SELECT id,task,due,status,version FROM reminders
          WHERE owner=%s AND chat=%s AND job_id=%s ORDER BY (status='pending') DESC,due,id LIMIT %s""",(*params,limit+1)).fetchall()
    root=f"case:{case_id}"
    details=case["details"]
    nodes=[{"id":root,"category":"case","company":case["company"],"role":case["role"],
            "status":case["status"],"version":case["version"],"source":{"table":"jobs","id":case_id}}]
    edges=[]
    def link(node,relation):
        nodes.append(node);edges.append({"from":root,"to":node["id"],"relation":relation})
    def excerpt(text,n):
        text=str(text or "")
        return {"preview":text[:n],"truncated":len(text)>n}
    if details.get("contact_name"):
        link({"id":root+":contact","category":"person","name":details["contact_name"],
              "role":details.get("contact_role"),"source":{"table":"jobs","id":case_id,"field":"contact_name","version":case["version"]}},"contact")
    if details.get("next_action"):
        link({"id":root+":action","category":"commitment",**excerpt(details["next_action"],600),
              "due":details.get("next_action_at"),"source":{"table":"jobs","id":case_id,"field":"next_action","version":case["version"]}},"next_action")
    for r in reminders[:limit]:
        link({"id":f"reminder:{r['id']}","category":"reminder",**excerpt(r["task"],600),
              "status":r["status"],"due":r["due"],"version":r["version"],"source":{"table":"reminders","id":r["id"]}},"has_reminder")
    for e in events[:limit]:
        link({"id":f"event:{e['id']}","category":"event","kind":e["kind"],**excerpt(e["summary"],600),
              "date":e["created_at"],"source":{"table":"events","id":e["id"]}},"historical_event")
    return encoded({"nodes":nodes,"edges":edges,
      "omitted":{"events_more":len(events)>limit,"reminders_more":len(reminders)>limit},
      "rule":"Graph is a bounded view of stored records, not invented facts. Retrieve original record for omitted or truncated detail. Historical events never override current state."})
