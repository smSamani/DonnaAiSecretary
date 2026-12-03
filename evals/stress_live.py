"""Larger, hard-negative, temporal and incremental synthetic retrieval test.
Requires explicit live opt-in and a disposable DB. Never use production data."""
from __future__ import annotations
import asyncio, os,sys,uuid,json,logging,time,random
from pathlib import Path
from datetime import datetime,timedelta,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from donna.repository import Repository
from donna.retrieval import Retriever,GeminiEmbedder,vec
from donna.types import Scope,Action,Application,ApplicationPatch
from corpus import TARGETS,QUERIES,ROLES,LOCATIONS,TOPICS
from retrieval_live import apply,rank_unique,compute
logging.disable(logging.CRITICAL)
COUNT=1000
NEAR=60
def make_rows():
    for i,t in enumerate(TARGETS):yield i,*t
    for j in range(NEAR):
        target=j%len(TARGETS);company,role,loc,summary,event,remind=TARGETS[target]
        variant=j//len(TARGETS)
        # Similar roles and terms, different organization/city/actual constraint.
        alt_topics=[
        ('routine route planning for commercial cargo without offshore wind constraints','interview about cargo manifests, not crew transfer'),
        ('weekly demand forecast for durable products with long shelf lives','assessment on retail pricing, not spoilage'),
        ('evaluate retrieval for product manuals and customer support','discussion of support citations, not legal contracts'),
        ('simulate ordinary commuter flow during dry weather','discussion about routine capacity, not emergency evacuation'),
        ('map property insurance claims and customer feedback','discussion of house insurance, not bicycle theft'),
        ]
        alt_summary,alt_event=alt_topics[variant]
        yield len(TARGETS)+j,f"{company} {['Services','Analytics','Research','Partners','Solutions'][variant]}",role,LOCATIONS[(j+2)%len(LOCATIONS)],f"Adjacent job, {summary}; actual scope: {alt_summary}",alt_event,f"Follow up on {alt_summary}"
    for i in range(len(TARGETS)+NEAR,COUNT):
        k=i-len(TARGETS)-NEAR
        company=f"Fictional {['Cedar','Amber','Ivory','Willow','Silver','Granite','Violet','Mosaic','Nimbus','Ember','Juniper','Copper'][k%12]} {k:04}"
        role=ROLES[k%len(ROLES)];loc=LOCATIONS[(k*7)%12];summary=TOPICS[(k*5)%12]
        yield i,company,role,loc,summary,f"Historical generic recruitment note about {summary}.",f"Follow up with {company}."
async def main():
    ds=os.environ.get('DONNA_TEST_DATABASE_URL','');key=os.environ.get('GEMINI_API_KEY')
    if os.environ.get('DONNA_LIVE_SMOKE')!='yes' or not key or 'donna_v2_test' not in ds:raise ValueError('synthetic-only opt-in required')
    repo=Repository(ds);repo.initialize();scope=Scope(owner='stress-'+str(uuid.uuid4()),chat='synthetic')
    ids=[];rids=[];due=datetime.now(timezone.utc)+timedelta(days=1)
    # Populate fixture-only records in one transaction through the actual domain writer;
    # authorization behavior is covered in offline and live smoke tests.
    with repo.conn() as c:
        for i,company,role,loc,summary,event,remind in make_rows():
            j=repo._apply(c,scope,Action(kind='create_case',application=Application(company=company,role=role,location=loc,summary=summary,requirements=['Python','SQL'],status='applied')))
            jid=str(j['case_id']);ids.append(jid)
            repo._apply(c,scope,Action(kind='update_case',case_id=jid,expected_version=1,event_kind='interview',note=event))
            r=repo._apply(c,scope,Action(kind='create_reminder',case_id=jid,task=remind,due=due));rids.append(str(r['reminder_id']))
        c.execute("UPDATE jobs SET created_at=now()-interval '180 days' WHERE owner=%s AND chat=%s",(scope.owner,scope.chat))
        c.execute("UPDATE events SET created_at=now()-interval '150 days' WHERE owner=%s AND chat=%s",(scope.owner,scope.chat))
        c.execute("UPDATE reminders SET due=now()-interval '90 days',status='completed',delivered_at=now()-interval '90 days' WHERE owner=%s AND chat=%s",(scope.owner,scope.chat))
    # 0.15 USD estimated cap, no retries or key rotation. Only synthetic texts.
    emb=GeminiEmbedder(key,repo,.15,'UTC',.15);del key
    retr=Retriever(repo,emb);indexed=0;start=time.monotonic()
    try:
        while True:
            n=await retr.index(scope);indexed+=n
            if not n:break
            if indexed%500==0:print(f'Indexed {indexed} chunks',file=sys.stderr,flush=True)
        # Original queries stress-tested again; new discriminating queries contain independently labelled unique evidence.
        queries=list(QUERIES)+[(i,f"{t[0]} – {t[4]}",'en','event') for i,t in enumerate(TARGETS)]
        vectors=await emb.embed([q[1] for q in queries]);details=[]
        for (target,q,lang,kind),v in zip(queries,vectors,strict=True):
            rows=retr._search(scope,q,v,30)
            ids_rank=rank_unique(rows);lids=rank_unique(retr._search(scope,q,None,30))
            with repo.conn() as c: dense=rank_unique(c.execute('SELECT job_id FROM chunks WHERE owner=%s AND chat=%s AND embedding_model=%s AND embedding IS NOT NULL ORDER BY embedding <=> %s::vector LIMIT 30',(scope.owner,scope.chat,emb.model,vec(v))).fetchall())
            rank=lambda ranked:ranked.index(ids[target])+1 if ids[target] in ranked else 0
            details.append(dict(target=TARGETS[target][0],query=q,language=lang,kind=kind,hybrid=rank(ids_rank),lexical=rank(lids),dense=rank(dense),reminder_source_rank=next((i+1 for i,r in enumerate(rows) if r['source_kind']=='reminder' and r['source_id']==rids[target]),0) if kind=='reminder' else None))
        # Update one old case and create a truly new one. Count which chunks need indexing.
        before=repo.get_case(scope,ids[0])
        with repo.conn() as c:
            old=c.execute("SELECT id,embedding::text FROM chunks WHERE owner=%s AND chat=%s AND job_id=%s AND source_kind='event' ORDER BY id", (scope.owner,scope.chat,ids[0])).fetchall()
        changed=apply(repo,scope,Action(kind='update_case',case_id=ids[0],expected_version=before['version'],application_patch=ApplicationPatch(summary='NEW CURRENT: optimiser for hydrogen-powered autonomous maintenance vessels in the North Sea, using a novel tidal-current constraint'),event_kind='note',note='New decision: hydrogen vessels and tidal-current optimisation replace the old wave-only project.'))
        new=apply(repo,scope,Action(kind='create_case',application=Application(company='Saffron Meridian',role='Space weather analyst',location='Bonn',summary='forecast solar flares and geomagnetic storm disruption to satellites')))
        new_id=str(new['result']['case_id'])
        newly_indexed=0
        while True:
            n=await retr.index(scope);newly_indexed+=n
            if not n:break
        with repo.conn() as c:
            old_after=c.execute("SELECT id,embedding::text FROM chunks WHERE owner=%s AND chat=%s AND job_id=%s AND source_kind='event' ORDER BY id",(scope.owner,scope.chat,ids[0])).fetchall()
            missing=c.execute('SELECT count(*) n FROM chunks WHERE owner=%s AND chat=%s AND embedding IS NULL',(scope.owner,scope.chat)).fetchone()['n']
        new_query=await retr.search_detailed(scope,'پیش بینی شراره خورشیدی و اختلال ماهواره ها به علت طوفان ژئومغناطیسی')
        update_query=await retr.search_detailed(scope,'North Sea hydrogen maintenance vessels tidal current optimisation')
        new_rank=rank_unique(new_query['results']);upd_rank=rank_unique(update_query['results'])
        ambiguous=await retr.resolve(scope,'Data Analyst')
        empty_scope=Scope(owner='other-'+str(uuid.uuid4()),chat='synthetic')
        foreign=await retr.search_detailed(empty_scope,'Cedar Quay marine logistics')
        result={'cases':COUNT,'events':COUNT,'historical_reminders':COUNT,'near_duplicates':NEAR,'indexed_chunks':indexed,'elapsed_seconds':round(time.monotonic()-start,2),'metrics':{m:compute([x for x in details if x['kind']!='reminder'],m) for m in ['hybrid','dense','lexical']},'reminder_source_metrics':compute([x for x in details if x['kind']=='reminder'],'reminder_source_rank'),'incremental':{'newly_indexed_chunks':newly_indexed,'missing_embeddings_after_update':missing,'historical_event_vectors_retained':all(any(x['id']==y['id'] and x['embedding']==y['embedding'] for y in old_after) for x in old),'new_case_rank':new_rank.index(new_id)+1 if new_id in new_rank else 0,'updated_case_rank':upd_rank.index(ids[0])+1 if ids[0] in upd_rank else 0,'current_summary':repo.get_case(scope,ids[0])['details']['summary']},'ambiguous_role_resolution':ambiguous['state'],'other_scope_results':len(foreign['results']),'details':details}
        with repo.conn() as c:r=c.execute('SELECT reserved,settled,unknown_spend FROM budget').fetchone()
        result['estimated_usd']={k:float(v) for k,v in r.items()}
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:await emb.client.aclose()
if __name__=='__main__':
    try:asyncio.run(main())
    except Exception as e:print(json.dumps({'error':type(e).__name__,'http_status':getattr(e,'status_code',None)}));sys.exit(1)
