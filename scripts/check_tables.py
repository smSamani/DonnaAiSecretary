import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.config import load_config

async def main():
    config = load_config()
    engine = create_async_engine(config.database_url)
    async with engine.begin() as conn:
        res = await conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema='public'"))
        print([r[0] for r in res.fetchall()])
    await engine.dispose()
asyncio.run(main())
