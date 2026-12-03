from datetime import datetime,timedelta,timezone
from donna.types import Scope,Action
from donna.retrieval import Retriever
import uuid
def create_reminder(repo,scope,text):
    p=repo.stage(scope,str(uuid.uuid4()),Action(kind='create_reminder',task=text,due=datetime.now(timezone.utc)+timedelta(days=1)))
    return repo.decision(scope,p['id'],True)['result']['reminder_id']
async def test_historical_standalone_reminder_is_retrievable_and_scoped(repo,scope):
    rid=create_reminder(repo,scope,'Send the unique amber project invoice.')
    other=Scope(owner='outside',chat='synthetic')
    create_reminder(repo,other,'Send the unique amber project invoice.')
    with repo.conn() as c:
        c.execute("UPDATE reminders SET status='completed',due=now()-interval '90 days' WHERE id=%s AND owner=%s AND chat=%s",(rid,scope.owner,scope.chat))
    r=Retriever(repo,None)
    found=await r.search_detailed(scope,'unique amber project invoice')
    rows=[x for x in found['results'] if x['source_kind']=='reminder']
    assert len(rows)==1 and rows[0]['source_id']==rid
    assert 'completed' in rows[0]['content'] and rows[0]['job_id'] is None
    resolved=await r.resolve(scope,'unique amber project invoice')
    assert resolved['state']=='not_found'
