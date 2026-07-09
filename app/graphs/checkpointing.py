from typing import AsyncGenerator, Any
import os
from contextlib import asynccontextmanager

@asynccontextmanager
async def get_checkpoint_saver() -> AsyncGenerator[Any, None]:
    """
    Returns a configured checkpointer for LangGraph.
    """
    db_url = os.environ.get("LANGGRAPH_CHECKPOINT_DATABASE_URL") or os.environ.get("DATABASE_URL")
    
    if db_url and "postgres" in db_url:
        try:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
            if "postgresql+asyncpg" in db_url:
                db_url = db_url.replace("postgresql+asyncpg", "postgresql")
            async with AsyncPostgresSaver.from_conn_string(db_url) as checkpointer:
                await checkpointer.setup()
                yield checkpointer
            return
        except ImportError:
            import logging
            logging.getLogger(__name__).warning("langgraph-checkpoint-postgres not installed, falling back to MemorySaver")
            
    try:
        from langgraph.checkpoint.memory import MemorySaver
        yield MemorySaver()
    except ImportError:
        yield None
