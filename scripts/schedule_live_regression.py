import os,sys,asyncio,logging
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from donna.agent import AgentRuntime
from donna.config import Settings
from donna.retrieval import Retriever
from donna.repository import Repository
from donna.types import Scope,Action
from uuid import uuid4
from datetime import datetime,timedelta,time
from zoneinfo import ZoneInfo
logging.disable(logging.CRITICAL)
async def main():
 if os.environ.get('DONNA_LIVE_SMOKE') != 'yes' or 'donna_v2_test' not in os.environ.get('DONNA_TEST_DATABASE_URL',''):
     raise SystemExit('Synthetic-only live opt-in required.')
 db=os.environ['DONNA_TEST_DATABASE_URL'];assert 'donna_v2_test' in db
 st=Settings(database_url=db,gemini_api_key=os.environ['GEMINI_API_KEY'],donna_provider='gemini',donna_model='gemini-flash-lite-latest',donna_embedding_provider='none',donna_api_daily_budget_usd=.1,donna_max_turns=8)
 repo=Repository(db);repo.initialize();scope=Scope(owner=str(uuid4()),chat='synthetic')
 zone=ZoneInfo('Europe/Istanbul');day=datetime.now(zone).date()+timedelta(days=1)
 for name,hour,approve in [('تماس با علی',10,True),('خرید آزمایشی',9,False)]:
  p=repo.stage(scope,str(uuid4()),Action(kind='create_reminder',task=name,due=datetime.combine(day,time(hour),zone)))
  repo.decision(scope,p['id'],approve)
 rt=AgentRuntime(repo,Retriever(repo,None),st)
 out=await rt.reply_ex(scope,'schedule','فردا صبح چیکار دارم؟')
 print('SCHEDULE:',out.text,flush=True)
 assert 'تماس با علی' in out.text and 'خرید آزمایشی' in out.text and not out.proposals
 assert len(repo.reminders(scope))==1
 print('LIVE_SCHEDULE_PASS',flush=True)
if __name__=='__main__':
 try:asyncio.run(main())
 except Exception as e:print('SAFE_FAILURE',type(e).__name__);sys.exit(1)
