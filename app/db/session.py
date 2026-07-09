from typing import AsyncGenerator, Optional
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession, AsyncEngine

# Global instances intentionally set to None
_engine: Optional[AsyncEngine] = None
_session_factory: Optional[async_sessionmaker[AsyncSession]] = None

def get_engine(database_url: str) -> AsyncEngine:
    global _engine
    if _engine is None:
        if not database_url:
            raise ValueError("database_url is required to initialize the database engine.")
            
        # Ensure async drivers are used
        if database_url.startswith("postgresql://") or database_url.startswith("postgres://"):
            if "asyncpg" not in database_url:
                database_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
                database_url = database_url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif database_url.startswith("sqlite://"):
            if "aiosqlite" not in database_url:
                database_url = database_url.replace("sqlite://", "sqlite+aiosqlite://", 1)
                
        # Disable connection pool for SQLite in memory to prevent sharing issues across async tasks
        # For Postgres, normal pooling applies.
        kwargs = {"echo": False}
        if "sqlite" in database_url:
            pass # SQLite doesn't support pool_pre_ping efficiently in async mode
        else:
            kwargs["pool_pre_ping"] = True
            
        _engine = create_async_engine(database_url, **kwargs)
    return _engine

def get_session_factory(database_url: str) -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        engine = get_engine(database_url)
        _session_factory = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False
        )
    return _session_factory

@asynccontextmanager
async def get_db_session(database_url: str) -> AsyncGenerator[AsyncSession, None]:
    """
    Context manager that provides an async session and handles commit/rollback.
    """
    factory = get_session_factory(database_url)
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

async def dispose_engine() -> None:
    """Safely dispose of the engine if it exists."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
