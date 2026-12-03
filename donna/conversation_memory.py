"""Long-term episodic conversation retrieval with raw provenance and local window expansion.
No assistant-generated assertion is treated as authoritative; returned roles/dates distinguish them."""
from __future__ import annotations
import asyncio, logging, hashlib
from datetime import datetime,timedelta
from collections import defaultdict
from .text import normalize
from .retrieval import vec
from .repository import encoded

log=logging.getLogger('donna.conversation_memory')

class ConversationMemory:
    def __init__(self,repo,embedder):
        self.repo,self.embedder=repo,embedder
    def refresh(self,s,limit=500):
        """New immutable turns are indexed once. Changes invalidate only the affected row."""
        with self.repo.conn() as c:
            rows=c.execute("""SELECT t.message_id,t.role,t.content,t.created_at FROM turns t
                LEFT JOIN conversation_vectors v ON (v.owner,v.chat,v.message_id,v.role)=(t.owner,t.chat,t.message_id,t.role)
                WHERE t.owner=%s AND t.chat=%s AND (v.message_id IS NULL OR v.content_hash<>md5(t.content))
                ORDER BY t.created_at,t.message_id,t.role LIMIT %s""",(*self.repo.scope(s),limit)).fetchall()
            for r in rows:
                c.execute("""INSERT INTO conversation_vectors(owner,chat,message_id,role,content_hash,content_norm)
                    VALUES(%s,%s,%s,%s,md5(%s),%s) ON CONFLICT(owner,chat,message_id,role)
                    DO UPDATE SET content_hash=EXCLUDED.content_hash,content_norm=EXCLUDED.content_norm,embedding=NULL,embedding_model=NULL
                    WHERE conversation_vectors.content_hash<>EXCLUDED.content_hash""",
                    (*self.repo.scope(s),r['message_id'],r['role'],r['content'],normalize(r['content'])))
        return len(rows)
    def _pending(self,s):
        with self.repo.conn() as c:
            return c.execute("""SELECT v.message_id,v.role,v.content_hash,t.content,t.created_at FROM conversation_vectors v
                JOIN turns t ON (t.owner,t.chat,t.message_id,t.role)=(v.owner,v.chat,v.message_id,v.role)
                WHERE v.owner=%s AND v.chat=%s AND (v.embedding IS NULL OR v.embedding_model<>%s)
                ORDER BY t.created_at,t.message_id,t.role LIMIT 100""",(*self.repo.scope(s),self.embedder.model)).fetchall()
    def _save(self,s,rows,vectors):
        with self.repo.conn() as c:
            for r,v in zip(rows,vectors,strict=True):
                c.execute("""UPDATE conversation_vectors SET embedding=%s::vector,embedding_model=%s
                    WHERE owner=%s AND chat=%s AND message_id=%s AND role=%s AND content_hash=%s""",
                    (vec(v),self.embedder.model,*self.repo.scope(s),r['message_id'],r['role'],r['content_hash']))
    async def index(self,s):
        await asyncio.to_thread(self.refresh,s)
        if not self.embedder:return 0
        rows=await asyncio.to_thread(self._pending,s)
        if rows:
            # Timestamp and speaker identify the evidence without synthesising facts.
            texts=[f"Speaker: {r['role']} | Date: {r['created_at'].isoformat()} | {r['content']}" for r in rows]
            vectors=await self.embedder.embed(texts)
            await asyncio.to_thread(self._save,s,rows,vectors)
        return len(rows)
    def _count_pending(self,s):
        with self.repo.conn() as c:
            total=c.execute('SELECT count(*) n FROM turns WHERE owner=%s AND chat=%s',self.repo.scope(s)).fetchone()['n']
            done=c.execute('SELECT count(*) n FROM conversation_vectors WHERE owner=%s AND chat=%s AND embedding IS NOT NULL AND embedding_model=%s',(*self.repo.scope(s),self.embedder.model if self.embedder else '')).fetchone()['n']
        return total-done
    def _rank(self,s,q,v=None,start=None,end=None,speaker=None,limit=6):
        # Exact tenant-first retrieval is adequate for personal scale and avoids HNSW post-filter loss.
        scoped="""FROM conversation_vectors v JOIN turns t ON (t.owner,t.chat,t.message_id,t.role)=(v.owner,v.chat,v.message_id,v.role)
            WHERE v.owner=%s AND v.chat=%s AND (%s::timestamptz IS NULL OR t.created_at>=%s)
            AND (%s::timestamptz IS NULL OR t.created_at<%s) AND (%s::text IS NULL OR t.role=%s)"""
        params=(*self.repo.scope(s),start,start,end,end,speaker,speaker)
        columns="t.message_id,t.role,t.content,t.created_at,t.case_id"
        qn=normalize(q)
        with self.repo.conn() as c:
            lex=c.execute("SELECT "+columns+", greatest(similarity(v.content_norm,%s),word_similarity(%s,v.content_norm)) score "+scoped+" ORDER BY score DESC,t.created_at DESC LIMIT 50",(qn,qn,*params)).fetchall() if qn else []
            sem=[]
            if v is not None:
                enc=vec(v)
                sem=c.execute("WITH scoped AS MATERIALIZED(SELECT "+columns+",v.embedding "+scoped+" AND v.embedding IS NOT NULL AND v.embedding_model=%s) SELECT message_id,role,content,created_at,case_id,1-(embedding<=>%s::vector) score FROM scoped ORDER BY embedding<=>%s::vector LIMIT 50",(*params,self.embedder.model,enc,enc)).fetchall()
        ranked={}
        for modality,rows,threshold,weight in [('semantic',sem,.20,3.0),('lexical',lex,.13,1.0)]:
            for i,r in enumerate(rows):
                if r['score']<threshold:continue
                key=(r['message_id'],r['role'])
                x=ranked.setdefault(key,{'row':r,'score':0.,'signals':{}})
                x['score']+=weight/(20+i+1);x['signals'][modality]=float(r['score'])
        return [x['row']|{'rank_score':x['score'],'signals':x['signals']} for x in sorted(ranked.values(),key=lambda x:-x['score'])[:limit]]
    def _neighbor_window(self,s,r,window=2):
        # Extend evidence only to immediate chronological neighbors within the same local episode.
        with self.repo.conn() as c:
            before=c.execute("""SELECT message_id,role,content,created_at FROM turns WHERE owner=%s AND chat=%s AND
                (created_at,message_id,role)<(%s,%s,%s) AND created_at>=%s ORDER BY created_at DESC,message_id DESC,role DESC LIMIT %s""",
                (*self.repo.scope(s),r['created_at'],r['message_id'],r['role'],r['created_at']-timedelta(minutes=20),window)).fetchall()
            after=c.execute("""SELECT message_id,role,content,created_at FROM turns WHERE owner=%s AND chat=%s AND
                (created_at,message_id,role)>(%s,%s,%s) AND created_at<=%s ORDER BY created_at,message_id,role LIMIT %s""",
                (*self.repo.scope(s),r['created_at'],r['message_id'],r['role'],r['created_at']+timedelta(minutes=20),window)).fetchall()
        return list(reversed(before))+after
    async def search(self,s,query,*,start=None,end=None,speaker=None,limit=6,expand=True,index_pending=True):
        if not query.strip():return {'evidence':[],'mode':'empty','unindexed':0}
        if start and (start.tzinfo is None):raise ValueError('start must include timezone')
        if end and (end.tzinfo is None):raise ValueError('end must include timezone')
        if start and end and start>=end:raise ValueError('invalid time range')
        await asyncio.to_thread(self.refresh,s)
        v=None;mode='lexical_only'
        if self.embedder:
            try:
                if index_pending:await self.index(s) # bounded one batch; background can catch up the rest
                v=(await getattr(self.embedder,'embed_query',self.embedder.embed)([query[:2000]]))[0];mode='hybrid'
            except Exception as e:log.warning('Conversation embedding unavailable (%s)',type(e).__name__);mode='lexical_fallback'
        rows=await asyncio.to_thread(self._rank,s,query[:2000],v,start,end,speaker,min(12,max(1,limit)))
        evidence=[]
        for r in rows:
            adjacent=await asyncio.to_thread(self._neighbor_window,s,r) if expand else []
            if start:adjacent=[a for a in adjacent if a['created_at']>=start]
            if end:adjacent=[a for a in adjacent if a['created_at']<end]
            evidence.append({k:r[k] for k in ('message_id','role','created_at','case_id','content','signals')}|{'neighbors':[{**a,'content':a['content'][:1000]} for a in adjacent]})
        return encoded({'evidence':evidence,'mode':mode,'unindexed':await asyncio.to_thread(self._count_pending,s),'provenance':'Raw conversation turns, not verified facts. Prefer user statements and authoritative state; distinguish historical and current statements; clarify conflicts.'})
