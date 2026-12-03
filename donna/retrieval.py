"""Hybrid retrieval with verified source provenance and tenant filtering."""
from __future__ import annotations
import asyncio, logging
from uuid import uuid4
from collections import defaultdict
from typing import Protocol
from openai import AsyncOpenAI
from .repository import encoded
from .text import normalize  # re-exported: donna.retrieval.normalize
from .types import Scope

log=logging.getLogger('donna.retrieval')

class Embedder(Protocol):
    model: str
    async def embed(self,texts:list[str])->list[list[float]]:...

class OpenAIEmbedder:
    model='text-embedding-3-small'
    def __init__(self,key,repo,budget=.5,tz=None,price_per_mtok=.02):
        self.client=AsyncOpenAI(api_key=key,max_retries=0,timeout=30)
        self.repo,self.budget,self.tz,self.price=repo,budget,tz,price_per_mtok
    async def embed(self,texts):
        if not texts:return []
        texts=[t[:8000] for t in texts]
        # Conservative estimate: one token per UTF-8 byte at the configured price, reserved before the request.
        amount=sum(len(t.encode()) for t in texts)*self.price/1_000_000
        day=await asyncio.to_thread(self.repo.reserve_budget,amount,self.budget,self.tz)
        try:
            res=await self.client.embeddings.create(model=self.model,input=texts,dimensions=768)
        except BaseException:
            # Unknown whether the request was billed: keep the reservation as spent (recorded as unknown).
            try:self.repo.settle_budget(day,amount,None)
            except Exception:log.warning('Budget settlement failed after embedding error')
            raise
        usage=getattr(res,'usage',None)
        tokens=getattr(usage,'prompt_tokens',None) or getattr(usage,'total_tokens',None)
        try:await asyncio.to_thread(self.repo.settle_budget,day,amount,(tokens*self.price/1_000_000) if tokens else None)
        except Exception:log.warning('Budget settlement failed; reservation kept')
        return [x.embedding for x in sorted(res.data,key=lambda x:x.index)]

def vec(v):
    if len(v)!=768: raise ValueError('768-dimensional embedding required')
    return '['+','.join(str(float(x)) for x in v)+']'

VAGUE={'it','this','that','this case','that case','that job','this job','اون','این','اون کار','این کار','همین','hamin','oon','in','un'}

def score_cases(rows,q):
    """Pure explicit/alias matcher over (job+alias) rows. Returns candidate matches, best first.
    - exact company/alias equality scores 3; a company/alias phrase inside the text scores 2;
    - company (or alias) plus ALL role words, in any order, scores 4 (+0.01 per role word, so
      'Senior Data Analyst' beats 'Data Analyst' when the query names the longer role);
    - when the best score is a phrase/role match and more than one distinct company matched,
      every match is returned so the caller reports ambiguity instead of dropping a company."""
    qn=normalize(q);qt=set(qn.split())
    found={}
    for row in rows:
        name,role,alias=[normalize(row.get(k) or '') for k in ('company','role','alias')]
        score=0;company_hit=0
        for item in (name,alias):
            if not item:continue
            if qn==item:company_hit=max(company_hit,3)
            elif len(item)>=3 and f' {item} ' in f' {qn} ':company_hit=max(company_hit,2)
        score=company_hit
        if role:
            rt=role.split()
            if (company_hit>=2 and set(rt)<=qt) or (name and f'{name} {role}' in qn):
                score=max(score,4+len(rt)/100)
        if score and (row['id'] not in found or found[row['id']]['score']<score):
            found[row['id']]={k:v for k,v in row.items() if k!='alias'}|{'score':score}
    if not found:return []
    ranked=sorted(found.values(),key=lambda x:-x['score'])
    best=ranked[0]['score']
    if best!=3 and len({normalize(x['company']) for x in ranked})>1:
        return encoded(ranked)
    return encoded([x for x in ranked if x['score']==best])

class Retriever:
    def __init__(self,repo,embedder:Embedder|None):
        self.repo,self.embedder=repo,embedder
        self.embed_failures=0  # observable counter of embedder failures since start
        self.last_mode=None
    def _refresh_reminders(self,s):
        """Materialize historical and active reminders as scoped, versioned evidence.
        No model calls. Status and due-time updates invalidate only changed embeddings."""
        with self.repo.conn() as c:
            rows=c.execute("""SELECT r.id,r.job_id,r.task,r.due,r.status,j.company,j.role
                FROM reminders r LEFT JOIN jobs j ON j.id=r.job_id AND j.owner=r.owner AND j.chat=r.chat
                WHERE r.owner=%s AND r.chat=%s AND (r.job_id IS NULL OR j.deleted_at IS NULL)""",self.repo.scope(s)).fetchall()
            for r in rows:
                label=f"{r['company']} – {r['role'] or ''}" if r['company'] else 'Standalone reminder'
                body=f"{label} | Reminder | {r['due'].isoformat()} | Status: {r['status']} | Task: {r['task']}"
                c.execute("""INSERT INTO chunks(id,owner,chat,job_id,source_id,source_kind,ordinal,content,content_norm)
                    VALUES(%s,%s,%s,%s,%s,'reminder',0,%s,%s)
                    ON CONFLICT(owner,chat,source_id,ordinal) DO UPDATE SET content=EXCLUDED.content,content_norm=EXCLUDED.content_norm,embedding=NULL,embedding_model=NULL
                    WHERE chunks.content<>EXCLUDED.content""",(uuid4(),*self.repo.scope(s),r['job_id'],r['id'],body,normalize(body)))
    def _pending(self,s):
        with self.repo.conn() as c:
            return c.execute("""SELECT ch.id,ch.content FROM chunks ch LEFT JOIN jobs j ON j.id=ch.job_id AND j.owner=ch.owner AND j.chat=ch.chat
            WHERE ch.owner=%s AND ch.chat=%s AND (ch.job_id IS NULL OR j.deleted_at IS NULL) AND (embedding IS NULL OR embedding_model<>%s)
            ORDER BY ch.source_id,ch.ordinal LIMIT 100""",(*self.repo.scope(s),self.embedder.model)).fetchall()
    def _save(self,s,rows,vectors):
        with self.repo.conn() as c:
            for row,v in zip(rows,vectors,strict=True):
                c.execute("UPDATE chunks SET embedding=%s::vector,embedding_model=%s WHERE id=%s AND owner=%s AND chat=%s AND content=%s",(vec(v),self.embedder.model,row['id'],*self.repo.scope(s),row['content']))
    async def index(self,s):
        await asyncio.to_thread(self._refresh_reminders,s)
        if not self.embedder:return 0
        rows=await asyncio.to_thread(self._pending,s)
        if rows:
            vectors=await self.embedder.embed([r['content'] for r in rows])
            await asyncio.to_thread(self._save,s,rows,vectors)
        return len(rows)
    def _exact(self,s,q):
        with self.repo.conn() as c:
            rows=c.execute("""SELECT j.id,j.company,j.role,j.status,j.version,j.created_at,a.alias FROM jobs j
             LEFT JOIN aliases a ON a.job_id=j.id AND a.owner=j.owner AND a.chat=j.chat
             WHERE j.owner=%s AND j.chat=%s AND j.deleted_at IS NULL""",self.repo.scope(s)).fetchall()
        return score_cases(rows,q)
    def _search(self,s,q,vector,limit):
        base="""FROM chunks ch LEFT JOIN jobs j ON j.id=ch.job_id AND j.owner=ch.owner AND j.chat=ch.chat
        WHERE ch.owner=%s AND ch.chat=%s AND (ch.job_id IS NULL OR j.deleted_at IS NULL)"""
        cols="ch.id,ch.job_id,ch.source_id,ch.source_kind,ch.ordinal,ch.content,j.company,j.role,j.status,j.version"
        qn=normalize(q)
        with self.repo.conn() as c:
            lexical=[]
            if qn:
                # Normalized on both sides (chunks fall back to raw content until backfilled).
                txt="coalesce(ch.content_norm,ch.content)"
                lexical=c.execute("SELECT "+cols+f", greatest(similarity({txt},%s),word_similarity(%s,{txt})) score "+base+" ORDER BY score DESC,ch.id LIMIT 30",(qn,qn,*self.repo.scope(s))).fetchall()
            semantic=[]
            if vector is not None:
                v=vec(vector)
                # Exact, tenant-first vector retrieval for a personal assistant. Materializing the
                # scoped set prevents approximate HNSW post-filtering from missing newly inserted rows.
                semantic=c.execute("WITH scoped AS MATERIALIZED (SELECT "+cols+",ch.embedding "+base+
                    " AND ch.embedding_model=%s AND ch.embedding IS NOT NULL) "
                    "SELECT id,job_id,source_id,source_kind,ordinal,content,company,role,status,version,1-(embedding <=> %s::vector) score FROM scoped ORDER BY embedding <=> %s::vector,id LIMIT 60",
                    (*self.repo.scope(s),self.embedder.model,v,v)).fetchall()
        named={str(r['id']) for r in self._exact(s,q)}
        ranked={}
        for modality,rows,threshold,weight in [('lexical',lexical,.15,1.0),('vector',semantic,.20,3.0)]:
            for i,r in enumerate(rows):
                if r['score']<threshold:continue
                rec=ranked.setdefault(r['id'],{'row':{k:v for k,v in r.items() if k!='score'},'rrf':0.,'signals':{}})
                rec['signals'][modality]=float(r['score'])
                rec['rrf']+=weight/(20+i+1)
        # Prevent one case with many similar chunks from crowding out all competing cases.
        count=defaultdict(int); results=[]
        for rec in sorted(ranked.values(),key=lambda x:(str(x['row']['job_id']) not in named if named else False,-x['rrf'])):
            r=rec['row']
            key=r['job_id'] or r['source_id']
            if count[key]>=3:continue
            count[key]+=1;results.append(r|{'rank_score':rec['rrf'],'signals':rec['signals']})
            if len(results)>=limit:break
        return encoded(results)
    async def search_detailed(self,s,query,limit=9):
        """Like search(), but reports how the results were produced:
        mode 'hybrid' (lexical + vector), 'lexical_fallback' (embedder configured but failed; logged and
        counted) or 'lexical_only' (no embedder). `degraded` is true whenever vectors were not used."""
        if not query.strip():return {'results':[],'mode':'empty','degraded':False}
        await asyncio.to_thread(self._refresh_reminders,s)
        vector=None;mode='lexical_only'
        if self.embedder:
            try:
                vector=(await getattr(self.embedder,'embed_query',self.embedder.embed)([query]))[0];mode='hybrid'
            except Exception as e:
                self.embed_failures+=1;mode='lexical_fallback'
                # Log only the exception type: never expose messages that may carry credentials.
                log.warning('Embedding unavailable (%s); using lexical-only search',type(e).__name__)
        self.last_mode=mode
        results=await asyncio.to_thread(self._search,s,query[:1000],vector,limit)
        return {'results':results,'mode':mode,'degraded':vector is None}
    async def search(self,s,query,limit=9):
        return (await self.search_detailed(s,query,limit))['results']
    async def resolve(self,s,query,reply_message=None,active=None):
        exact=await asyncio.to_thread(self._exact,s,query)
        if len(exact)==1:return {'state':'resolved','method':'explicit_or_alias','matches':exact}
        if len(exact)>1:return {'state':'ambiguous','method':'explicit_or_alias','matches':exact}
        # Context only for a genuinely vague reference, not an unrelated specific name.
        if normalize(query) in VAGUE:
            jid=await asyncio.to_thread(self.repo.reply_case,s,reply_message);method='reply'
            if not jid and active:jid=active;method='active_context'
            if jid:
                try:
                    j=await asyncio.to_thread(self.repo.get_case,s,jid)
                    r={'state':'resolved','method':method,'matches':[{k:j[k] for k in ('id','company','role','status','version')}]}
                    if method=='active_context':
                        r['needs_echo']=True
                        r['note']='Inferred from the recent conversation. Name the company and role in your reply so the user can check.'
                    return r
                except Exception:pass
        detail=await self.search_detailed(s,query)
        matches={}
        for r in detail['results']:
            if not r['job_id']:continue  # standalone reminder evidence is not a case target
            matches.setdefault(r['job_id'],{'id':r['job_id'],'company':r['company'],'role':r['role'],'status':r['status'],'version':r['version'],'evidence':[]})['evidence'].append({'source_id':r['source_id'],'source_kind':r['source_kind'],'excerpt':r['content'],'signals':r['signals']})
        # Hybrid may be fuzzy: ask for explicit user confirmation of target before mutation.
        return {'state':'ambiguous' if matches else 'not_found','method':'hybrid','retrieval':detail['mode'],'degraded':detail['degraded'],'matches':list(matches.values())[:5]}

class GeminiEmbedder:
    """Gemini's real embedding endpoint, using 768 dimensions and explicit provenance."""
    model='gemini-embedding-001:768'
    def __init__(self,key,repo,budget=.5,tz=None,price_per_mtok=.15):
        import httpx
        if not key:raise ValueError('Gemini embedding credentials are not configured')
        self.client=httpx.AsyncClient(base_url='https://generativelanguage.googleapis.com/v1beta/',headers={'x-goog-api-key':key},timeout=30)
        self.repo,self.budget,self.tz,self.price=repo,budget,tz,price_per_mtok
    async def embed(self,texts):
        if not texts:return []
        texts=[t[:8000] for t in texts]
        amount=sum(len(t.encode()) for t in texts)*self.price/1_000_000
        day=await asyncio.to_thread(self.repo.reserve_budget,amount,self.budget,self.tz)
        try:
            response=await self.client.post('models/gemini-embedding-001:batchEmbedContents',json={'requests':[{'model':'models/gemini-embedding-001','content':{'parts':[{'text':t}]},'outputDimensionality':768} for t in texts]})
            response.raise_for_status()
            vectors=[e['values'] for e in response.json()['embeddings']]
            if len(vectors)!=len(texts) or any(len(v)!=768 for v in vectors):raise ValueError('Invalid embedding shape')
        except BaseException:
            await asyncio.to_thread(self.repo.settle_budget,day,amount,None)
            raise
        # Gemini embed response does not report token usage; retain estimate explicitly.
        await asyncio.to_thread(self.repo.settle_budget,day,amount,None)
        return vectors
