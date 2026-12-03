import os,sys,asyncio,logging
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from donna.agent import AgentRuntime
from donna.config import Settings
from donna.retrieval import Retriever
from donna.repository import Repository
from donna.types import Scope
from uuid import uuid4
logging.disable(logging.CRITICAL)
async def main():
 if os.environ.get('DONNA_LIVE_SMOKE') != 'yes' or 'donna_v2_test' not in os.environ.get('DONNA_TEST_DATABASE_URL',''):
     raise SystemExit('Synthetic-only live opt-in required.')
 st=Settings(database_url=os.environ['DONNA_TEST_DATABASE_URL'], gemini_api_key=os.environ['GEMINI_API_KEY'],donna_provider='gemini',donna_model='gemini-flash-lite-latest',donna_embedding_provider='none',donna_api_daily_budget_usd=.20,donna_max_turns=8,donna_input_price_per_mtok=.30,donna_output_price_per_mtok=2.5)
 repo=Repository(st.database_url);repo.initialize();scope=Scope(owner=str(uuid4()),chat='synthetic')
 rt=AgentRuntime(repo,Retriever(repo,None),st)
 first='farda bayad beram kharid ina noon begiram o moz proteghal\nru Interview proposalam ham bayad kaar konm\nye zang bayad be Alex bezanm saat 10 sobh'
 second='9 miram kharid\nsaat 12 zohr ham miram ro interview kaar konm'
 out=await rt.reply_ex(scope,'u1',first)
 print('TURN 1',out.text,[(p['action']['task'],p['action']['due']) for p in out.proposals],flush=True)
 with repo.conn() as c: rows=c.execute('select task,state,local_date,local_time,question from task_intents where owner=%s and chat=%s',(scope.owner,scope.chat)).fetchall()
 print('ROWS1',rows,flush=True)
 assert len(rows)==3 and len(out.proposals)==1 and sum(r['state']=='open' for r in rows)==2
 rt=AgentRuntime(repo,Retriever(repo,None),st)
 out=await rt.reply_ex(scope,'u2',second)
 print('TURN 2',out.text,[(p['action']['task'],p['action']['due']) for p in out.proposals],flush=True)
 with repo.conn() as c: rows=c.execute('select task,state,local_date,local_time,question from task_intents where owner=%s and chat=%s',(scope.owner,scope.chat)).fetchall()
 print('ROWS2',rows,flush=True)
 assert len(rows)==3
 print('PROPOSALS',len(repo.pending(scope)),flush=True)
 assert len(out.proposals)>=1 and len(repo.pending(scope))>=2
 if len(out.proposals)==1 and sum(r['state']=='open' for r in rows)==1:
  out=await rt.reply_ex(scope,'u3','kharid 9 sobh')
  print('TURN 3',out.text,[(p['action']['task'],p['action']['due']) for p in out.proposals],flush=True)
 assert len(repo.pending(scope))==3
 assert not repo.reminders(scope)
 print('LIVE_MULTI_TURN_PASS',flush=True)
if __name__=='__main__':
 try: asyncio.run(main())
 except Exception as e: print('SAFE_FAILURE',type(e).__name__,flush=True);sys.exit(1)
