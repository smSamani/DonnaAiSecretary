import argparse,asyncio
from .config import Settings,telegram_startup_problems
from .repository import Repository
from .retrieval import Retriever, OpenAIEmbedder, GeminiEmbedder
from .agent import AgentRuntime
from .service import Service
from .telegram import run

def main():
    p=argparse.ArgumentParser(description='Donna v2');p.add_argument('command',choices=['init-db','run']);args=p.parse_args()
    settings=Settings();repo=Repository(settings.database_url)
    if args.command=='init-db':repo.initialize();print('Donna schema initialized');return
    if not settings.donna_enable_live_api:raise SystemExit('Live API disabled.')
    problems=telegram_startup_problems(settings)  # provider-aware: no OpenAI key needed for a Gemini-only setup
    if problems:raise SystemExit('Not starting: '+'; '.join(problems))
    embedder=None
    if settings.donna_embedding_provider=='openai':
        embedder=OpenAIEmbedder(settings.openai_api_key,repo,settings.donna_api_daily_budget_usd,settings.donna_timezone,settings.donna_embedding_price_per_mtok)
    elif settings.donna_embedding_provider=='gemini':
        embedder=GeminiEmbedder(settings.gemini_api_key,repo,settings.donna_api_daily_budget_usd,settings.donna_timezone,settings.donna_embedding_price_per_mtok)
    retrieval=Retriever(repo,embedder)
    runtime=AgentRuntime(repo,retrieval,settings)
    asyncio.run(run(Service(repo,retrieval,runtime,settings.donna_timezone),settings))
if __name__=='__main__':main()
