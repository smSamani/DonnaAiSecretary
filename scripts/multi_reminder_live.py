"""Synthetic-only real Gemini smoke. Never points at production data."""
import asyncio,os,sys,logging
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from donna.config import Settings
from donna.repository import Repository
from donna.retrieval import Retriever
from donna.agent import AgentRuntime
from donna.types import Scope
from uuid import uuid4
logging.disable(logging.CRITICAL)
async def main():
    if os.environ.get('DONNA_LIVE_SMOKE') != 'yes' or 'donna_v2_test' not in os.environ.get('DONNA_TEST_DATABASE_URL',''):
        raise SystemExit('Synthetic-only live opt-in required.')
    db=os.environ['DONNA_TEST_DATABASE_URL']
    assert 'donna_v2_test' in db
    st=Settings(database_url=db,gemini_api_key=os.environ['GEMINI_API_KEY'],donna_provider='gemini',donna_model='gemini-flash-lite-latest',donna_embedding_provider='none',donna_max_turns=8,donna_api_daily_budget_usd=.15,donna_input_price_per_mtok=.30,donna_output_price_per_mtok=2.5)
    repo=Repository(db);repo.initialize()
    scope=Scope(owner=str(uuid4()),chat='synthetic')
    rt=AgentRuntime(repo,Retriever(repo,None),st)
    out=await rt.reply_ex(scope,'synthetic1','فردا ساعت ۲ بعدازظهر یادم بنداز به علی زنگ بزنم و به سارا ایمیل بزنم. مرغ بریونی رو هم یادم بنداز بخرم.')
    print('Proposals:',[(p['action']['task'],p['action']['due']) for p in out.proposals])
    print('Clarification:',out.question['prompt'] if out.question else None)
    print('Response:',out.text)
    assert len(out.proposals)==2 and out.question and not repo.reminders(scope)
    print('LIVE_MULTI_REMINDER=PASS')
if __name__=='__main__':
    try:asyncio.run(main())
    except Exception as e:print('SAFE_FAILURE',type(e).__name__);sys.exit(1)
