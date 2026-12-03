import asyncio,subprocess,pathlib,os,sys,logging,uuid
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from donna.config import Settings
from donna.repository import Repository
from donna.retrieval import Retriever,GeminiEmbedder
from donna.agent import AgentRuntime
from donna.types import Scope
logging.disable(logging.CRITICAL)
async def main():
    key=os.environ.get('GEMINI_API_KEY')
    if not key or os.environ.get('DONNA_LIVE_SMOKE')!='yes':
        raise RuntimeError('Explicit synthetic-only live smoke opt-in and injected Gemini credential required.')
    if 'donna_v2_test' not in os.environ.get('DONNA_TEST_DATABASE_URL',''):
        raise RuntimeError('An isolated synthetic database is required.')
    st=Settings(database_url=os.environ['DONNA_TEST_DATABASE_URL'],gemini_api_key=key,donna_provider='gemini',donna_model='gemini-flash-lite-latest',donna_embedding_provider='gemini',donna_input_price_per_mtok=.30,donna_output_price_per_mtok=2.5,donna_embedding_price_per_mtok=.15,donna_api_daily_budget_usd=.15,donna_max_turns=4,donna_max_output_tokens=600)
    del key
    repo=Repository(st.database_url);repo.initialize()
    scope=Scope(owner=str(uuid.uuid4()),chat='synthetic')
    emb=GeminiEmbedder(st.gemini_api_key,repo,.15,st.donna_timezone,.15)
    retr=Retriever(repo,emb);runtime=AgentRuntime(repo,retr,st)
    try:
        r,staged,_=await runtime.reply(scope,'synthetic1','Create a tracked job application for Synthetic Oak Ltd, Data Analyst in London. They require Python, SQL and forecasting. I applied yesterday. Please prepare it for my approval.')
        print('Live model reply:',r[:340]);print('Staged proposals:',len(staged),'DB cases before approval:',len(repo.inventory(scope)))
        if len(staged)!=1 or repo.inventory(scope):raise RuntimeError('Approval invariant failed')
        applied=repo.decision(scope,staged[0]['id'],True)
        print('Synthetic approval:',applied['status'],'cases after approval:',len(repo.inventory(scope)))
        if applied['status']!='applied':raise RuntimeError('Approval failed')
        indexed=await retr.index(scope); print('Live embedding chunks indexed:',indexed)
        result=await retr.search_detailed(scope,'شغلی در لندن که تحلیل داده و پیش‌بینی میخواست')
        print('Persian hybrid retrieval:',result['mode'],'degraded:',result['degraded'],'top:',result['results'][0]['company'] if result['results'] else None)
        if result['degraded'] or not result['results'] or result['results'][0]['company']!='Synthetic Oak Ltd':raise RuntimeError('Retrieval smoke failed')
        r2,staged2,_=await runtime.reply(scope,'synthetic2','شرکت Synthetic Oak Ltd برای چه موقعیتی بود و چه مهارت‌هایی می‌خواست؟ فقط جواب بده و چیزی ذخیره نکن.')
        print('Read-only reply:',r2[:380]);print('Unrequested proposals:',len(staged2))
        if staged2:raise RuntimeError('Read only invariant failed')
        with repo.conn() as c:
            row=c.execute('SELECT reserved,settled,unknown_spend FROM budget').fetchone()
        print('Estimated/settled USD:',{k:float(v) for k,v in row.items()})
        print('LIVE_DONNA_SMOKE=PASS')
    finally:
        await emb.client.aclose()
        client=getattr(runtime.agent.model,'_client',None)
        if client and hasattr(client,'close'):await client.close()
if __name__=='__main__':
    try: asyncio.run(main())
    except Exception as e:print('SAFE_FAILURE',type(e).__name__,getattr(e,'status_code',None),getattr(e,'name',None));sys.exit(1)
