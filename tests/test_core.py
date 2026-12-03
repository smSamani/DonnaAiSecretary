import json,math,re
from datetime import datetime,timedelta,timezone
from uuid import uuid4
import pytest
from donna.types import Action,Application,Scope
from donna.repository import Conflict
from donna.retrieval import Retriever
from donna.agent import Context,make_agent,resolve_case,propose_action
from agents.tool_context import ToolContext

def create(repo,s,company='Steel Door',role='Data Analyst',summary='Forecasting inventory and warehouse demand',aliases=None):
    a=Action(kind='create_case',application=Application(company=company,role=role,summary=summary,aliases=aliases or []))
    request=str(uuid4());p=repo.stage(s,request,a)
    assert p==repo.stage(s,request,a)
    assert repo.inventory(s)==[] or all(x['company']!=company or x['role']!=role for x in repo.inventory(s))
    result=repo.decision(s,p['id'],True)
    assert result==repo.decision(s,p['id'],True)
    return result['result']['case_id']
class FixtureEmbeddings:
    """Deterministic test-only semantic fixture, not a claimed model quality benchmark."""
    model='fixture-768-v1'
    async def embed(self,texts):
        groups=[['warehouse','inventory','stock','demand','انبار','موجودی'],['hospital','patient','clinical','healthcare','بیمار'],['analytics','data analyst','sql','dashboard'],['engineer','software','typescript']]
        out=[]
        for text in texts:
            t=text.casefold(); v=[0.0]*768
            for i,group in enumerate(groups):
                v[i]=float(any(x in t for x in group))
            if not any(v):v[767]=1.
            out.append(v)
        return out

def test_approval_is_scoped_and_idempotent(repo,scope):
    a=Action(kind='create_case',application=Application(company='Newco',role='Developer'))
    p=repo.stage(scope,'message1',a)
    assert repo.inventory(scope)==[]
    with pytest.raises(Conflict):repo.decision(Scope(owner='stranger',chat='test'),p['id'],True)
    assert repo.decision(scope,p['id'],True)['status']=='applied'
    assert repo.decision(scope,p['id'],True)['status']=='applied'
    assert len(repo.inventory(scope))==1
    with repo.conn() as c:
        assert c.execute("SELECT count(*) n FROM audit WHERE action_id=%s",(p['id'],)).fetchone()['n']==1

def test_reject_expire_and_two_step_delete(repo,scope):
    jid=create(repo,scope)
    a=Action(kind='delete_case',case_id=jid,expected_version=1)
    p=repo.stage(scope,'delete1',a)
    assert repo.decision(scope,p['id'],True)['status']=='confirming'
    assert len(repo.inventory(scope))==1
    assert repo.decision(scope,p['id'],False)['status']=='rejected'
    p=repo.stage(scope,'delete2',a)
    assert repo.decision(scope,p['id'],True)['status']=='confirming'
    assert repo.decision(scope,p['id'],True,True)['status']=='applied'
    assert repo.inventory(scope)==[]
    p=repo.stage(scope,'late',Action(kind='create_case',application=Application(company='Never')))
    with repo.conn() as c:c.execute("UPDATE approvals SET expires_at=now()-interval '1 second' WHERE id=%s",(p['id'],))
    assert repo.decision(scope,p['id'],True)['status']=='expired'

def test_optimistic_update_and_event(repo,scope):
    jid=create(repo,scope)
    a=Action(kind='update_case',case_id=jid,expected_version=1,event_kind='follow_up_email',note='Emailed recruiter')
    b=Action(kind='update_case',case_id=jid,expected_version=1,event_kind='interview',note='Interview next week',status='interview')
    p,q=repo.stage(scope,'p',a),repo.stage(scope,'q',b)
    assert repo.decision(scope,p['id'],True)['status']=='applied'
    assert repo.decision(scope,q['id'],True)['status']=='conflict'
    j=repo.get_case(scope,jid)
    assert j['version']==2 and len(j['events'])==1 and j['events'][0]['summary']=='Emailed recruiter'

async def test_hybrid_real_pgvector_scope_provenance(repo,scope):
    a=create(repo,scope,aliases=['SD'])
    b=create(repo,scope,'Careco','Healthcare Analyst','Hospital patient flow modelling')
    other=Scope(owner='other-'+scope.owner,chat=scope.chat)
    create(repo,other,'Invisible','Analyst','Inventory demand private note')
    r=Retriever(repo,FixtureEmbeddings())
    assert await r.index(scope)>=2
    assert (await r.resolve(scope,'SD'))['matches'][0]['id']==a
    evidence=await r.search(scope,'موجودی انبار')
    assert evidence and evidence[0]['job_id']==a
    assert 'vector' in evidence[0]['signals']
    assert evidence[0]['source_id'] and evidence[0]['source_kind']=='case'
    results=await r.search(scope,'patient')
    assert results[0]['job_id']==b
    assert all(x['company']!='Invisible' for x in results+evidence)
    resolution=await r.resolve(scope,'stock')
    assert resolution['state']=='ambiguous' and resolution['matches'][0]['id']==a
    repo.record_turn(scope,'m1','assistant','Discussed case',a)
    assert (await r.resolve(scope,'that case','m1'))['matches'][0]['id']==a

async def test_multiple_roles_are_ambiguous(repo,scope):
    a=create(repo,scope,'ACME','Data Analyst')
    b=create(repo,scope,'ACME','Software Engineer')
    r=Retriever(repo,None)
    assert (await r.resolve(scope,'ACME'))['state']=='ambiguous'
    match=await r.resolve(scope,'ACME Data Analyst')
    assert match['state']=='resolved' and match['matches'][0]['id']==a

def test_reminder_claim_retry_and_no_double_delivery(repo,scope):
    jid=create(repo,scope)
    a=Action(kind='create_reminder',case_id=jid,task='Call recruiter',due=datetime.now(timezone.utc)+timedelta(minutes=1))
    p=repo.stage(scope,'rem',a)
    rid=repo.decision(scope,p['id'],True)['result']['reminder_id']
    with repo.conn() as c:c.execute("UPDATE reminders SET due=now()-interval '1 second' WHERE id=%s",(rid,))
    due=repo.claim_due()
    assert any(str(r['id'])==rid for r in due)
    assert not any(str(r['id'])==rid for r in repo.claim_due())
    row=next(r for r in due if str(r['id'])==rid)
    repo.mark_delivered(row)
    assert not any(str(r['id'])==rid for r in repo.claim_due())

async def test_sdk_tool_adapter_never_applies(repo,scope):
    jid=create(repo,scope)
    ctx=Context(repo,Retriever(repo,None),scope,'turn')
    wrap=ToolContext(context=ctx,tool_name="propose_action",tool_call_id="call",tool_arguments="")
    a=Action(kind='update_case',case_id=jid,expected_version=1,note='called',event_kind='call')
    args=json.dumps({'action':a.model_dump(mode='json')})
    rejected=await propose_action.on_invoke_tool(wrap,args)
    assert 'Resolve' in rejected
    resolved=json.loads(await resolve_case.on_invoke_tool(wrap,json.dumps({'query':'Steel Door'})))
    assert resolved['state']=='resolved'
    assert 'staged' in await propose_action.on_invoke_tool(wrap,args)
    assert repo.get_case(scope,jid)['events']==[]
    assert repo.decision(scope,ctx.staged[0]['id'],True)['status']=='applied'
    assert len(repo.get_case(scope,jid)['events'])==1

def test_sdk_agent_configuration():
    agent=make_agent()
    assert agent.model=='gpt-6-luna'
    assert agent.model_settings.parallel_tool_calls is False
    assert agent.model_settings.max_tokens==600
    assert set(t.name for t in agent.tools)=={'resolve_case','select_case','read_case','search_memory','list_inventory','list_reminders','propose_action'}

def test_due_requires_timezone():
    with pytest.raises(ValueError):
        Action(kind='create_reminder',task='Call',due=datetime.now())
