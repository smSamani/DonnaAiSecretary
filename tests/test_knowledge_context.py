from uuid import uuid4
from datetime import datetime,timezone,timedelta
from donna.types import Action,Application,Scope
from donna.context_builder import build_context

def approve(repo,scope,action):
    p=repo.stage(scope,str(uuid4()),action)
    return repo.decision(scope,p['id'],True)['result']

def test_graph_is_scoped_and_preserves_current_state(repo,scope):
    jid=approve(repo,scope,Action(kind='create_case',application=Application(company='Acme',role='Analyst',contact_name='Alex',next_action='Email Alex')))['case_id']
    other=Scope(owner='other',chat=scope.chat)
    approve(repo,other,Action(kind='create_case',application=Application(company='Foreign',contact_name='Private Person')))
    approve(repo,scope,Action(kind='create_reminder',case_id=jid,task='Call Alex',due=datetime.now(timezone.utc)+timedelta(days=1)))
    repo.record_turn(scope,'1','user','x'*10000,jid)
    ctx,_=build_context(repo,scope,'What was the plan?',reply_to='1')
    graph=ctx['linked_knowledge']
    assert {n['category'] for n in graph['nodes']}=={'case','person','commitment','reminder'}
    assert 'Private Person' not in str(graph)
    assert all('source' in n for n in graph['nodes'])
    assert ctx['explicit_reply']['truncated']
    with repo.conn() as c:
        raw=c.execute('select content from turns where owner=%s and chat=%s and message_id=%s',(*repo.scope(scope),'1')).fetchone()
    assert len(raw['content'])==10000
