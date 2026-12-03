from donna.conversation_memory import ConversationMemory
from donna.types import Scope
from datetime import datetime,timedelta,timezone
class Embed:
    model='fixture:768'
    calls=[]
    async def embed(self,texts):
        self.calls.extend(texts)
        return [[1.]+[0.]*767 if 'amber' in t.lower() else [0.,1.]+[0.]*766 for t in texts]
async def test_long_term_conversation_scoping_and_incremental_index(repo,scope):
    other=Scope(owner='another',chat='same')
    repo.record_turn(scope,'old','user','The amber workshop code was North Pier.')
    repo.record_turn(other,'old','user','The amber workshop code was secret other account.')
    for i in range(20):repo.record_turn(scope,'later'+str(i),'assistant','Unrelated scheduling conversation.')
    with repo.conn() as c:c.execute("UPDATE turns SET created_at=now()-interval '90 days' WHERE owner=%s AND chat=%s AND message_id='old'",(scope.owner,scope.chat))
    e=Embed();e.calls=[];memory=ConversationMemory(repo,e)
    assert await memory.index(scope)==21
    assert await memory.index(scope)==0
    found=await memory.search(scope,'amber workshop',index_pending=False)
    assert found['evidence'][0]['message_id']=='old'
    assert 'other account' not in str(found)
    assert found['unindexed']==0
    repo.record_turn(scope,'new','user','amber workshop moved to South Pier.')
    assert await memory.index(scope)==1
    assert await memory.index(scope)==0
    now=datetime.now(timezone.utc)
    date_filtered=await memory.search(scope,'amber workshop',start=now-timedelta(days=1),index_pending=False)
    assert all(x['message_id']!='old' for x in date_filtered['evidence'])
async def test_neighbor_expansion_preserves_raw_provenance(repo,scope):
    repo.record_turn(scope,'1','user','The unusual green violin.')
    repo.record_turn(scope,'2','assistant','Do you mean the rehearsal from Tuesday?')
    memory=ConversationMemory(repo,None)
    r=await memory.search(scope,'unusual green violin')
    assert r['evidence'][0]['message_id']=='1'
    assert any(x['message_id']=='2' for x in r['evidence'][0]['neighbors'])
