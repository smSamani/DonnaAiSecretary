from donna.context_builder import build_context
from donna.types import Action,Application,Scope
from uuid import uuid4
def case(repo,s,company):
    p=repo.stage(s,str(uuid4()),Action(kind='create_case',application=Application(company=company,role='Analyst')))
    return repo.decision(s,p['id'],True)['result']['case_id']
def test_explicit_old_reply_precedes_recent_case(repo,scope):
    old=case(repo,scope,'Old Case')
    new=case(repo,scope,'New Case')
    repo.record_turn(scope,'17','assistant','Old Case interview moved to Monday',old)
    for i in range(18,36):
        repo.record_turn(scope,str(i),'assistant','New case register',new)
    ctx,active=build_context(repo,scope,'that interview',reply_to='17')
    assert active==old
    assert ctx['explicit_reply']['content']=='Old Case interview moved to Monday'
    assert ctx['relevant_case']['company']=='Old Case'
def test_unknown_reply_does_not_use_recent_other_case(repo,scope):
    new=case(repo,scope,'New Case')
    repo.record_turn(scope,'4','assistant','New Case',new)
    foreign=Scope(owner='other',chat='test')
    repo.record_turn(foreign,'99','user','private unrelated')
    ctx,active=build_context(repo,scope,'what about this?',reply_to='99')
    assert active is None and ctx['explicit_reply'] is None
    assert ctx['relevant_case'] is None
def test_explicit_reply_without_case_preserves_content(repo,scope):
    repo.record_turn(scope,'2','assistant','Would you prefer tomorrow or Friday?')
    ctx,active=build_context(repo,scope,'Friday',reply_to='2')
    assert ctx['explicit_reply']['content'].endswith('Friday?')
    assert active is None

async def test_missing_explicit_reply_asks_without_running_model(repo,scope):
    from donna.agent import AgentRuntime
    from donna.config import Settings
    from donna.retrieval import Retriever
    st=Settings(database_url=repo.dsn)
    rt=AgentRuntime(repo,Retriever(repo,None),st,model='not-a-real-model')
    text,props,active=await rt.reply(scope,'new','اون چی بود؟',reply_message='missing')
    assert 'منظورت' in text and not props and active is None
