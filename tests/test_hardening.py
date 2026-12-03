"""Regression tests for the H1-H4 / M1-M2 hardening pass. All data is synthetic; no network, no live model.
Tests without the `repo` fixture need no database. Tests with it need DONNA_TEST_DATABASE_URL (see conftest)."""
import json,logging
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo
import pytest
from agents.models.interface import Model,ModelResponse
from agents.tool_context import ToolContext
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall,ResponseOutputMessage,ResponseOutputText
from donna.agent import INSTRUCTIONS,AgentRuntime,Context,propose_action,resolve_case,select_case
from donna.budget import estimate_run_cost,usage_cost
from donna.patching import merge_update
from donna.preview import build_preview
from donna.repository import Conflict
from donna.retrieval import Retriever,score_cases
from donna.service import Service
from donna.text import chunk_header,chunk_text,normalize
from donna.types import Action,Application,ApplicationPatch

# ---------- helpers ----------
def job(**kw):
    d={'company':'ACME','role':'Data Analyst','status':'interview','version':3,
       'details':{'company':'ACME','role':'Data Analyst','status':'interview','requirements':['SQL','Python'],'strengths':['stats'],'gaps':['Tableau'],'aliases':['AC']}}
    return d|kw
def svc():return Service(None,None,None,'Europe/Istanbul')
def future(days=1):return datetime.now(timezone.utc)+timedelta(days=days)
def make_case(repo,s,company='Hardco',role='Analyst',**app):
    p=repo.stage(s,str(uuid4()),Action(kind='create_case',application=Application(company=company,role=role,**app)))
    return repo.decision(s,p['id'],True)['result']['case_id']
def apply(repo,s,action):
    p=repo.stage(s,str(uuid4()),action)
    assert repo.decision(s,p['id'],True)['status']=='applied'
    return p
def tool(ctx,name):return ToolContext(context=ctx,tool_name=name,tool_call_id='call',tool_arguments='')
def say(text):return ResponseOutputMessage(id='msg_1',type='message',role='assistant',status='completed',content=[ResponseOutputText(type='output_text',text=text,annotations=[])])
def call(name,args):return ResponseFunctionToolCall(type='function_call',name=name,call_id='call_1',arguments=json.dumps(args))
class Scripted(Model):
    def __init__(self,items,usage=None):self.items=iter(items);self.usage=usage or Usage()
    async def get_response(self,*a,**k):
        if k['model_settings'].tool_choice == 'interpret_turn':
            return ModelResponse(output=[call('interpret_turn',{'plan':{'route':'other'}})],usage=self.usage,response_id=None)
        item=next(self.items)
        if isinstance(item,Exception):raise item
        return ModelResponse(output=[item],usage=self.usage,response_id=None)
    async def stream_response(self,*a,**k):
        raise AssertionError('not used')
        yield
def settings(**kw):
    d=dict(donna_model='unused',donna_max_output_tokens=600,donna_max_turns=5,donna_timezone='UTC',donna_api_daily_budget_usd=1e9,
           donna_input_price_per_mtok=.10,donna_output_price_per_mtok=.50,donna_active_case_ttl_minutes=30)
    return SimpleNamespace(**(d|kw))
def budget_row(repo):
    day=datetime.now(ZoneInfo('UTC')).date()
    with repo.conn() as c:
        c.execute("INSERT INTO budget(day) VALUES(%s) ON CONFLICT DO NOTHING",(day,))
        r=c.execute("SELECT reserved,settled,unknown_spend FROM budget WHERE day=%s",(day,)).fetchone()
    return {k:float(v) for k,v in r.items()}
class FixedVector:
    model='fixture-768-v1'
    async def embed(self,texts):return [[1.0]+[0.0]*767 for _ in texts]
class FailingEmbedder:
    model='fixture-768-v1'
    async def embed(self,texts):raise RuntimeError('sk-secret-123 should never be logged')

# ---------- H1: partial updates (no database) ----------
def test_patch_preserves_status_lists_and_identity():
    m=merge_update(job(),ApplicationPatch(contact_email='r@example.com'))
    assert m['status']=='interview' and m['company']=='ACME' and m['role']=='Data Analyst'
    d=m['details']
    assert d['requirements']==['SQL','Python'] and d['strengths']==['stats'] and d['gaps']==['Tableau'] and d['aliases']==['AC']
    assert d['contact_email']=='r@example.com'
    assert [c['field'] for c in m['changes']]==['contact_email']

def test_patch_lists_append_dedupe_and_clear_is_explicit():
    m=merge_update(job(),ApplicationPatch(requirements=['sql','Docker'],clear_fields=['gaps']))
    assert m['details']['requirements']==['SQL','Python','Docker']
    assert 'gaps' not in m['details']
    assert merge_update(job(),ApplicationPatch(summary='x'))['details']['gaps']==['Tableau']

def test_patch_status_only_when_present():
    assert merge_update(job(),ApplicationPatch(),'offer')['status']=='offer'
    assert merge_update(job(),ApplicationPatch(status='offer'))['status']=='offer'
    assert merge_update(job(),None)['status']=='interview'

def test_patch_cannot_set_and_clear_same_field():
    with pytest.raises(ValueError):ApplicationPatch(summary='x',clear_fields=['summary'])

def test_update_requires_patch_not_full_application_and_nonempty():
    cid=uuid4()
    with pytest.raises(ValueError):Action(kind='update_case',case_id=cid,expected_version=1,application=Application(company='X'))
    with pytest.raises(ValueError):Action(kind='update_case',case_id=cid,expected_version=1,application_patch=ApplicationPatch())
    with pytest.raises(ValueError):Action(kind='create_case',application=Application(company='X'),application_patch=ApplicationPatch(summary='s'))

def test_action_fields_set_survive_storage_round_trip():
    a=Action(kind='update_case',case_id=uuid4(),expected_version=3,application_patch=ApplicationPatch(contact_email='r@example.com'))
    payload=a.payload()
    assert payload['application_patch']=={'contact_email':'r@example.com'}
    b=Action.model_validate(json.loads(json.dumps(payload)))
    assert b.application_patch.model_fields_set=={'contact_email'}
    assert b.payload()==payload

def test_application_patch_preserves_status_and_lists_in_database(repo,scope):
    jid=make_case(repo,scope,'Patchco','Analyst',status='interview',requirements=['SQL'],strengths=['stats'],gaps=['Tableau'])
    p=apply(repo,scope,Action(kind='update_case',case_id=jid,expected_version=1,application_patch=ApplicationPatch(contact_email='r@example.com')))
    j=repo.get_case(scope,jid)
    assert j['status']=='interview' and j['version']==2 and j['company']=='Patchco' and j['role']=='Analyst'
    assert j['details']['requirements']==['SQL'] and j['details']['strengths']==['stats'] and j['details']['gaps']==['Tableau']
    assert j['details']['contact_email']=='r@example.com'
    with repo.conn() as c:stored=c.execute("SELECT action FROM approvals WHERE id=%s",(p['id'],)).fetchone()['action']
    assert Action.model_validate(stored).application_patch.model_fields_set=={'contact_email'}
    # a patch that changes nothing is refused at stage time
    with pytest.raises(Conflict):repo.stage(scope,str(uuid4()),Action(kind='update_case',case_id=jid,expected_version=2,status='interview'))

# ---------- H2: approval cards (no database) ----------
def test_delete_card_names_target_and_effects_not_just_uuid():
    cid=uuid4();a=Action(kind='delete_case',case_id=cid,expected_version=3)
    card=svc().card({'id':'x','action':a.payload(),'preview':build_preview(a,case=job(),pending_for_case=2)})
    assert 'ACME – Data Analyst' in card and 'interview' in card and 'version 3' in card
    assert 'Cancels 2 pending reminder(s)' in card and str(cid) not in card

def test_clear_reminders_card_shows_scope_and_count():
    a=Action(kind='clear_reminders')
    sample=[{'task':f'task {i}','due':'2030-01-01T09:00:00+00:00'} for i in range(5)]
    card=svc().card({'id':'x','action':a.payload(),'preview':build_preview(a,reminders={'count':7,'sample':sample})})
    assert 'ALL pending reminders' in card and 'Reminders affected: 7' in card and '2 more' in card and 'task 0' in card

def test_reschedule_card_shows_old_and_new_due_in_local_time():
    rid=uuid4();a=Action(kind='reschedule_reminder',reminder_id=rid,expected_version=1,due=datetime(2030,1,2,9,0,tzinfo=timezone.utc))
    r={'id':str(rid),'task':'Call recruiter','due':'2030-01-01T09:00:00+00:00','status':'pending','version':1,'company':'ACME','role':'Data Analyst'}
    card=svc().card({'id':'x','action':a.payload(),'preview':build_preview(a,reminder=r)})
    assert 'Call recruiter' in card and 'ACME – Data Analyst' in card
    assert '2030-01-01 12:00' in card and '2030-01-02 12:00' in card and '→' in card  # Europe/Istanbul is UTC+3

def test_update_card_shows_exact_edits_and_no_defaulted_fields():
    a=Action(kind='update_case',case_id=uuid4(),expected_version=3,status='offer',application_patch=ApplicationPatch(contact_email='r@example.com',requirements=['Docker']))
    card=svc().card({'id':'x','action':a.payload(),'preview':build_preview(a,case=job())})
    assert 'Status: interview → offer' in card and 'Contact email: (none) → r@example.com' in card and 'Requirements: add Docker' in card
    assert 'tracked' not in card

def test_inferred_target_is_flagged_and_legacy_card_is_not_approvable_looking():
    a=Action(kind='close_case',case_id=uuid4(),expected_version=3)
    assert 'inferred from the recent conversation' in svc().card({'id':'x','action':a.payload(),'preview':build_preview(a,case=job(),inferred=True)})
    assert 'cannot be approved' in svc().card({'id':'x','action':a.payload()})

def test_cards_from_real_stage_database(repo,scope):
    jid=make_case(repo,scope,'Cardco','Planner');s=svc();s.repo=repo
    with pytest.raises(Conflict):repo.stage(scope,str(uuid4()),Action(kind='clear_reminders'))
    rids=[]
    for t in ('Call A','Send B'):
        p=repo.stage(scope,str(uuid4()),Action(kind='create_reminder',case_id=jid,task=t,due=future()))
        card=s.card(p)
        assert f'Task: {t}' in card and 'Cardco – Planner' in card and 'Expires:' in card
        rids.append(repo.decision(scope,p['id'],True)['result']['reminder_id'])
    card=s.card(repo.stage(scope,str(uuid4()),Action(kind='clear_reminders')))
    assert 'ALL pending reminders' in card and 'Reminders affected: 2' in card and 'Call A' in card and 'Send B' in card
    assert 'Cardco – Planner' in s.card(repo.stage(scope,str(uuid4()),Action(kind='clear_reminders',case_id=jid)))
    rem=next(r for r in repo.reminders(scope) if r['id']==rids[0]);new=future(3)
    card=s.card(repo.stage(scope,str(uuid4()),Action(kind='reschedule_reminder',reminder_id=rids[0],expected_version=rem['version'],due=new)))
    old_s,new_s=s._when(rem['due']),s._when(new.isoformat())
    assert 'Call A' in card and '→' in card and old_s in card and new_s in card and old_s!=new_s
    card=s.card(repo.stage(scope,str(uuid4()),Action(kind='delete_case',case_id=jid,expected_version=1)))
    assert 'Cardco – Planner' in card and 'version 1' in card and jid not in card and 'Cancels 2 pending reminder(s)' in card
    assert 'same company and role' in s.card(repo.stage(scope,str(uuid4()),Action(kind='create_case',application=Application(company='cardco',role='planner'))))

def test_approval_without_stored_preview_cannot_be_approved(repo,scope):
    p=repo.stage(scope,str(uuid4()),Action(kind='create_case',application=Application(company='Legacyco')))
    with repo.conn() as c:c.execute("UPDATE approvals SET preview=NULL WHERE id=%s",(p['id'],))
    with pytest.raises(Conflict):repo.decision(scope,p['id'],True)
    assert repo.inventory(scope)==[]
    assert repo.decision(scope,p['id'],False)['status']=='rejected'

def test_tampered_approval_payload_is_refused(repo,scope):
    p=repo.stage(scope,str(uuid4()),Action(kind='create_case',application=Application(company='Orig')))
    with repo.conn() as c:c.execute("UPDATE approvals SET action=jsonb_set(action,'{application,company}','\"Evil\"') WHERE id=%s",(p['id'],))
    with pytest.raises(Conflict):repo.decision(scope,p['id'],True)
    assert repo.inventory(scope)==[]

# ---------- H3: stale active-case fallback ----------
def test_active_case_is_bounded_by_age_and_turn_count(repo,scope):
    jid=make_case(repo,scope)
    repo.record_turn(scope,'m1','assistant','about the case',jid)
    assert repo.active_case(scope)==jid
    for i in range(6):repo.record_turn(scope,f'c{i}','user','casual chat')
    assert repo.active_case(scope) is None  # pushed out of the last-6-turn window
    repo.record_turn(scope,'m2','assistant','about the case again',jid)
    assert repo.active_case(scope)==jid
    with repo.conn() as c:c.execute("UPDATE turns SET created_at=now()-interval '31 minutes' WHERE owner=%s AND chat=%s",(scope.owner,scope.chat))
    assert repo.active_case(scope) is None  # older than the TTL

async def test_vague_reference_without_fresh_context_is_not_resolved(repo,scope):
    make_case(repo,scope)
    res=await Retriever(repo,None).resolve(scope,'that job',None,None)
    assert res['state'] in ('not_found','ambiguous') and res['method']=='hybrid'

async def test_casual_turn_after_case_turn_is_not_tagged_with_the_case(repo,scope):
    jid=make_case(repo,scope)
    repo.record_turn(scope,'old','assistant','about the case',jid)
    rt=AgentRuntime(repo,Retriever(repo,None),settings(),model=Scripted([say('Hello!')]))
    reply,staged,touched=await rt.reply(scope,'chat1','hi there')
    assert reply=='Hello!' and touched is None
    with repo.conn() as c:row=c.execute("SELECT case_id FROM turns WHERE owner=%s AND chat=%s AND message_id='chat1' AND role='assistant'",(scope.owner,scope.chat)).fetchone()
    assert row['case_id'] is None

async def test_turn_that_resolved_a_case_is_tagged(repo,scope):
    jid=make_case(repo,scope,'Tagco','Analyst')
    rt=AgentRuntime(repo,Retriever(repo,None),settings(),model=Scripted([call('resolve_case',{'query':'Tagco'}),say('Found it.')]))
    reply,staged,touched=await rt.reply(scope,'chat2','what is up with Tagco?')
    assert touched==jid
    with repo.conn() as c:row=c.execute("SELECT case_id FROM turns WHERE owner=%s AND chat=%s AND message_id='chat2' AND role='assistant'",(scope.owner,scope.chat)).fetchone()
    assert str(row['case_id'])==jid

async def test_inferred_target_blocks_destructive_proposal_and_flags_card(repo,scope):
    jid=make_case(repo,scope,'Infco','Analyst')
    ctx=Context(repo,Retriever(repo,None),scope,'t1',None,jid)
    res=json.loads(await resolve_case.on_invoke_tool(tool(ctx,'resolve_case'),json.dumps({'query':'that job'})))
    assert res['state']=='resolved' and res['method']=='active_context' and res['needs_echo'] is True and jid in ctx.inferred
    delete=Action(kind='delete_case',case_id=jid,expected_version=1)
    out=await propose_action.on_invoke_tool(tool(ctx,'propose_action'),json.dumps({'action':delete.model_dump(mode='json')}))
    assert 'named explicitly' in out and ctx.staged==[]
    update=Action(kind='update_case',case_id=jid,expected_version=1,note='called')
    assert 'staged' in await propose_action.on_invoke_tool(tool(ctx,'propose_action'),json.dumps({'action':update.model_dump(mode='json')}))
    card=Service(repo,None,None).card(ctx.staged[0])
    assert 'Infco – Analyst' in card and 'inferred from the recent conversation' in card

# ---------- H4: budget ----------
def test_typical_message_reservation_is_realistic_and_bounded():
    text=json.dumps({'local_now':'2026-12-03T10:00:00+00:00','timezone':'UTC','recent_history':[],'current_user_text':'x'*300})
    cost=estimate_run_cost(text,INSTRUCTIONS,5,600,.10,.50)
    old=5*((150_000*.10+600*.50)/1_000_000)
    assert cost<old/5 and .50/cost>=40  # old model allowed ~6 messages/day at $0.50
    bigger=json.dumps({'recent_history':['y'*8000]*12,'current_user_text':'x'*300})
    assert estimate_run_cost(bigger,INSTRUCTIONS,5,600,.10,.50)>cost  # scales with measured input

def test_usage_cost_reports_none_when_usage_unreported():
    assert usage_cost(Usage(),.10,.50) is None
    assert usage_cost(None,.10,.50) is None
    assert usage_cost(SimpleNamespace(input_tokens=1000,output_tokens=100),.10,.50)==pytest.approx(.00015)

def test_budget_cap_is_enforced_and_refund_restores_headroom(repo):
    day=repo.reserve_budget(0.0,1e9,'UTC');cur=budget_row(repo)['reserved']
    with pytest.raises(Conflict):repo.reserve_budget(0.01,cur+0.005,'UTC')
    repo.reserve_budget(0.004,cur+0.005,'UTC')
    repo.settle_budget(day,0.004,0.0)
    assert budget_row(repo)['reserved']==pytest.approx(cur,abs=1e-9)

async def test_budget_is_settled_to_reported_usage(repo,scope):
    before=budget_row(repo)
    usage=Usage(requests=1,input_tokens=500,output_tokens=50,total_tokens=550)  # intake + general answer
    rt=AgentRuntime(repo,Retriever(repo,None),settings(),model=Scripted([say('ok')],usage))
    await rt.reply(scope,'b1','hello')
    after=budget_row(repo);expected=(1000*.10+100*.50)/1_000_000
    assert after['settled']-before['settled']==pytest.approx(expected)
    assert after['reserved']-before['reserved']==pytest.approx(expected)  # reservation replaced by actual
    assert after['unknown_spend']==before['unknown_spend']

async def test_unreported_usage_keeps_reservation_as_unknown(repo,scope):
    before=budget_row(repo)
    rt=AgentRuntime(repo,Retriever(repo,None),settings(),model=Scripted([say('ok')]))  # Usage() is all zeros
    await rt.reply(scope,'b2','hello')
    after=budget_row(repo);delta=after['unknown_spend']-before['unknown_spend']
    assert delta>0 and after['reserved']-before['reserved']==pytest.approx(delta) and after['settled']==before['settled']

async def test_failed_model_run_keeps_reservation_as_unknown_spend(repo,scope):
    before=budget_row(repo)
    rt=AgentRuntime(repo,Retriever(repo,None),settings(),model=Scripted([RuntimeError('boom')]))
    with pytest.raises(Exception):await rt.reply(scope,'f1','hello')
    after=budget_row(repo);delta=after['unknown_spend']-before['unknown_spend']
    assert delta>0 and after['reserved']-before['reserved']==pytest.approx(delta) and after['settled']==before['settled']

async def test_failure_before_any_model_call_refunds_fully(repo,scope,monkeypatch):
    before=budget_row(repo)
    def boom(*a,**k):raise RuntimeError('db down')
    monkeypatch.setattr(repo,'record_turn',boom)
    rt=AgentRuntime(repo,Retriever(repo,None),settings(),model=Scripted([say('never reached')]))
    with pytest.raises(RuntimeError):await rt.reply(scope,'f2','hello')
    after=budget_row(repo)
    assert after['reserved']-before['reserved']==pytest.approx(0,abs=1e-9) and after['unknown_spend']==before['unknown_spend']

# ---------- M1: multi-role / multi-company references ----------
def row(id,company,role,alias=None):
    return {'id':id,'company':company,'role':role,'status':'tracked','version':1,'created_at':'2026-12-01','alias':alias or company}
ROWS=[row('a','ACME','Data Analyst'),row('b','ACME','Software Engineer')]

def test_role_words_match_in_any_order_with_company():
    assert [m['id'] for m in score_cases(ROWS,'Data Analyst at ACME')]==['a']
    assert [m['id'] for m in score_cases(ROWS,'the acme analyst data role')]==['a']
    assert {m['id'] for m in score_cases(ROWS,'ACME')}=={'a','b'}

def test_query_naming_two_companies_is_not_silently_narrowed():
    rows=[row('a','ACME','Software Engineer'),row('c','Careco','Data Analyst')]
    assert {m['id'] for m in score_cases(rows,'Careco Data Analyst role, also Acme')}=={'a','c'}

def test_exact_company_name_is_not_overridden_by_another_companys_alias():
    rows=[row('s','Steel Door','Analyst'),row('o','Other Co','Analyst','door')]
    assert [m['id'] for m in score_cases(rows,'Steel Door')]==['s']

def test_longer_role_wins_and_duplicates_stay_ambiguous():
    rows=[row('d','ACME','Data Analyst'),row('s','ACME','Senior Data Analyst')]
    assert [m['id'] for m in score_cases(rows,'ACME senior data analyst')]==['s']
    assert [m['id'] for m in score_cases(rows,'ACME data analyst')]==['d']
    dup=[row('1','ACME','Data Analyst'),row('2','ACME','Data Analyst')]
    assert {m['id'] for m in score_cases(dup,'ACME Data Analyst')}=={'1','2'}

async def test_duplicate_company_role_cases_can_be_disambiguated_by_selection(repo,scope):
    a=make_case(repo,scope,'Dupco','Analyst');b=make_case(repo,scope,'Dupco','Analyst')
    res=await Retriever(repo,None).resolve(scope,'Dupco Analyst')
    assert res['state']=='ambiguous' and {m['id'] for m in res['matches']}=={a,b}
    assert all(m['created_at'] for m in res['matches'])
    repo.offer_candidates(scope,'req1',[m['id'] for m in res['matches']])
    assert repo.selectable(scope,'req1',a) is None  # same request: the user has not answered yet
    assert repo.selectable(scope,'req2',a)['id']==a
    assert repo.selectable(scope,'req2',str(uuid4())) is None

async def test_select_case_tool_needs_an_earlier_offer_and_gates_proposals(repo,scope):
    a=make_case(repo,scope,'Dupco','Analyst');b=make_case(repo,scope,'Dupco','Analyst')
    ctx1=Context(repo,Retriever(repo,None),scope,'turn1')
    res=json.loads(await resolve_case.on_invoke_tool(tool(ctx1,'resolve_case'),json.dumps({'query':'Dupco'})))
    assert res['state']=='ambiguous'
    assert 'not offered' in await select_case.on_invoke_tool(tool(ctx1,'select_case'),json.dumps({'case_id':a}))
    assert a not in ctx1.resolved
    ctx2=Context(repo,Retriever(repo,None),scope,'turn2')
    sel=json.loads(await select_case.on_invoke_tool(tool(ctx2,'select_case'),json.dumps({'case_id':a})))
    assert sel['state']=='resolved' and a in ctx2.resolved and ctx2.touched==a
    other=Action(kind='update_case',case_id=b,expected_version=1,note='x')
    assert 'Resolve' in await propose_action.on_invoke_tool(tool(ctx2,'propose_action'),json.dumps({'action':other.model_dump(mode='json')}))

# ---------- M2: normalization, chunks, observable lexical fallback ----------
def test_normalize_handles_arabic_variants_zwnj_and_digits():
    assert normalize('كتاب ياد')==normalize('کتاب یاد')
    assert normalize('می‌خواهم')==normalize('می خواهم')
    assert normalize('۱۲۳ ٤٥٦')=='123 456'
    assert normalize('Ａcme  Corp!')=='acme corp'

def test_chunks_are_paragraph_aware_bounded_and_prefixed():
    text='\n'.join(f'Line {i}: '+'x'*100 for i in range(20))
    ch=chunk_text(text)
    assert len(ch)>1 and all(len(c)<=700 for c in ch)
    for i in range(20):assert sum(f'Line {i}: ' in c for c in ch)==1  # lines are never split
    assert [len(c) for c in chunk_text('y'*1500)]==[700,700,300]
    assert chunk_header('ACME','Data Analyst','event','2026-12-03')=='ACME – Data Analyst – event – 2026-12-03'
    assert chunk_header('ACME',None,'case')=='ACME – case'

async def test_lexical_search_matches_persian_letter_variants(repo,scope):
    with repo.conn() as c:trigrams=c.execute("SELECT show_trgm(%s) t",('یاد',)).fetchone()['t']
    if not trigrams:pytest.skip('pg_trgm yields no trigrams for non-ASCII text under this database locale')
    fa='یادگیری ماشین';ar=fa.replace('ی','ي')
    jid=make_case(repo,scope,'Ravesh','Analyst',summary=ar+' و تحلیل')
    out=await Retriever(repo,None).search_detailed(scope,fa)
    assert out['results'] and out['results'][0]['job_id']==jid and 'lexical' in out['results'][0]['signals']

async def test_embedder_failure_is_observable_not_silent(repo,scope,caplog):
    make_case(repo,scope,'Obsco','Analyst',summary='warehouse forecasting')
    r=Retriever(repo,FailingEmbedder())
    with caplog.at_level(logging.WARNING,logger='donna.retrieval'):
        out=await r.search_detailed(scope,'warehouse forecasting')
    assert out['mode']=='lexical_fallback' and out['degraded'] is True and r.embed_failures==1 and out['results']
    assert any('lexical-only' in rec.getMessage() for rec in caplog.records)
    assert 'sk-secret' not in caplog.text and 'RuntimeError' in caplog.text
    res=await r.resolve(scope,'warehouse forecasting')
    assert res['degraded'] is True and res['retrieval']=='lexical_fallback'
    plain=await Retriever(repo,None).search_detailed(scope,'warehouse forecasting')
    assert plain['mode']=='lexical_only' and plain['degraded'] is True

async def test_unchanged_chunks_keep_embeddings_and_event_chunks_have_context(repo,scope):
    jid=make_case(repo,scope,'Embco','Analyst',summary='Forecasting inventory and warehouse demand')
    r=Retriever(repo,FixedVector())
    assert await r.index(scope)>=1
    def case_chunk():
        with repo.conn() as c:return c.execute("SELECT content,content_norm,embedding IS NOT NULL AS embedded FROM chunks WHERE source_id=%s AND source_kind='case' AND ordinal=0",(jid,)).fetchone()
    first=case_chunk()
    assert first['embedded'] and first['content'].startswith('Embco – Analyst – case') and first['content_norm']==normalize(first['content'])
    apply(repo,scope,Action(kind='update_case',case_id=jid,expected_version=1,event_kind='follow_up_email',note='Emailed recruiter'))
    assert case_chunk()['embedded']  # snapshot text unchanged, so no re-embedding
    with repo.conn() as c:ev=c.execute("SELECT content,content_norm,embedding IS NOT NULL AS embedded FROM chunks WHERE job_id=%s AND source_kind='event'",(jid,)).fetchone()
    assert ev['content'].startswith('Embco – Analyst – event – ') and 'emailed recruiter' in ev['content_norm'] and not ev['embedded']
    apply(repo,scope,Action(kind='update_case',case_id=jid,expected_version=2,application_patch=ApplicationPatch(summary='Completely different text')))
    assert not case_chunk()['embedded'] and 'Completely different text' in case_chunk()['content']  # changed text is re-embedded later
    assert await r.index(scope)>=1 and case_chunk()['embedded']

def test_backfill_fills_missing_normalized_text(repo,scope):
    jid=make_case(repo,scope,'Backco','Analyst',summary='Needs backfill')
    with repo.conn() as c:c.execute("UPDATE chunks SET content_norm=NULL WHERE job_id=%s",(jid,))
    assert repo.backfill_content_norm()>=1
    with repo.conn() as c:assert c.execute("SELECT count(*) n FROM chunks WHERE job_id=%s AND content_norm IS NULL",(jid,)).fetchone()['n']==0
