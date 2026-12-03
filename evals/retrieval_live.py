"""Run independent synthetic-case retrieval evaluation using the real Gemini embedder.
Explicit opt-in + isolated DB required. Does NOT use production data or Telegram."""
from __future__ import annotations
import os,sys,asyncio,uuid,logging,json
from pathlib import Path
from datetime import datetime, timedelta, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from donna.repository import Repository
from donna.retrieval import Retriever,GeminiEmbedder,vec
from donna.types import Scope, Action,Application
from corpus import TARGETS,QUERIES,ROLES,LOCATIONS,TOPICS
logging.disable(logging.CRITICAL)
def apply(repo,scope,action):
    s=repo.stage(scope,str(uuid.uuid4()),action)
    result=repo.decision(scope,s['id'],True)
    assert result['status']=='applied'
    return result
def rank_unique(rows):
    out=[]
    for r in rows:
        k=str(r['job_id'])
        if k not in out:out.append(k)
    return out
def compute(records,metric):
    rr=[x[metric] for x in records]
    return {'n':len(rr),'recall@1':round(sum(r==1 for r in rr)/len(rr),3),'recall@3':round(sum(0<r<=3 for r in rr)/len(rr),3),'mrr':round(sum(1/r if r else 0 for r in rr)/len(rr),3)}
async def main():
    ds=os.environ.get('DONNA_TEST_DATABASE_URL','')
    key=os.environ.get('GEMINI_API_KEY')
    if os.environ.get('DONNA_LIVE_SMOKE')!='yes' or not key or 'donna_v2_test' not in ds:raise ValueError('synthetic-only live opt-in required')
    repo=Repository(ds);repo.initialize();scope=Scope(owner='eval-'+str(uuid.uuid4()),chat='synthetic')
    ids=[]; reminder_ids=[]; due=datetime.now(timezone.utc)+timedelta(days=1)
    for i in range(120):
        if i<len(TARGETS):company,role,loc,summary,event,remind=TARGETS[i]
        else:
            j=i-len(TARGETS);company=f"Fictional {['Cedar','Amber','Ivory','Willow','Silver','Granite'][j%6]} {j:03}";role=ROLES[j%len(ROLES)];loc=LOCATIONS[(j*7)%12];summary=TOPICS[(j*5)%12];event=f"Generic follow-up about {summary} and the next hiring step.";remind=f"Follow up with {company}."
        apply(repo,scope,Action(kind='create_case',application=Application(company=company,role=role,location=loc,summary=summary,requirements=['Python','SQL'],status='applied')))
        j=next(r for r in repo.inventory(scope) if r['company']==company);jid=j['id'];ids.append(str(jid))
        apply(repo,scope,Action(kind='update_case',case_id=jid,expected_version=j['version'],event_kind='interview',note=event))
        rem=apply(repo,scope,Action(kind='create_reminder',case_id=jid,task=remind,due=due))
        reminder_ids.append(str(rem['result']['reminder_id']))
    # Simulate historical records by changing dates only in the disposable synthetic database.
    with repo.conn() as c:
        c.execute("UPDATE jobs SET created_at=now()-interval '180 days' WHERE owner=%s AND chat=%s",(scope.owner,scope.chat))
        c.execute("UPDATE events SET created_at=now()-interval '150 days' WHERE owner=%s AND chat=%s",(scope.owner,scope.chat))
        c.execute("UPDATE reminders SET due=now()-interval '90 days',status='completed',delivered_at=now()-interval '90 days' WHERE owner=%s AND chat=%s",(scope.owner,scope.chat))
    emb=GeminiEmbedder(key,repo,.15,'UTC',.15);del key
    retr=Retriever(repo,emb);indexed=0
    try:
        while True:
            n=await retr.index(scope);indexed+=n
            if not n:break
        qs=[q[1] for q in QUERIES]; vectors=await emb.embed(qs)
        records=[]
        for (target,q,lang,kind),v in zip(QUERIES,vectors,strict=True):
            desired=ids[target]
            hybrid_rows=retr._search(scope,q,v,30)
            hybrid=rank_unique(hybrid_rows)
            lexical=rank_unique(retr._search(scope,q,None,30))
            with repo.conn() as c:
                drows=c.execute('SELECT job_id FROM chunks WHERE owner=%s AND chat=%s AND embedding_model=%s AND embedding IS NOT NULL ORDER BY embedding <=> %s::vector LIMIT 30',(scope.owner,scope.chat,emb.model,vec(v))).fetchall()
            dense=rank_unique(drows)
            def rank(rows):return rows.index(desired)+1 if desired in rows else 0
            records.append({'target':TARGETS[target][0],'query':q,'language':lang,'kind':kind,'hybrid':rank(hybrid),'dense':rank(dense),'lexical':rank(lexical),'reminder_source_rank':next((i+1 for i,rr in enumerate(hybrid_rows) if rr['source_kind']=='reminder' and rr['source_id']==reminder_ids[target]),0) if kind=='reminder' else None})
        main=[x for x in records if x['kind']!='reminder']
        result={'synthetic_cases':120,'historical_events':120,'historical_reminders':120,'indexed_chunks':indexed,'metrics':{m:compute(main,m) for m in ['hybrid','dense','lexical']},'language':{lng:compute([x for x in main if x['language']==lng],'hybrid') for lng in ['en','fa','finglish']},'reminder_queries':[x for x in records if x['kind']=='reminder'],'reminder_evidence_metrics':compute([x for x in records if x['kind']=='reminder'],'reminder_source_rank'),'details':records}
        with repo.conn() as c:row=c.execute('SELECT reserved,settled,unknown_spend FROM budget').fetchone()
        result['estimated_usd']={k:float(v) for k,v in row.items()}
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:await emb.client.aclose()
if __name__=='__main__':
    try:asyncio.run(main())
    except Exception as e:print(json.dumps({'error':type(e).__name__,'status':getattr(e,'status_code',None)}));sys.exit(1)
