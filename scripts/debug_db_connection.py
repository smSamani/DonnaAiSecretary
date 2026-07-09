#!/usr/bin/env python3
import asyncio
import os
import sys
from pathlib import Path

# Ensure app is in path
sys.path.insert(0, str(Path(__file__).parent.parent))

async def main():
    print("Testing DB connection...")
    try:
        import sqlalchemy
    except ImportError:
        print("SQLAlchemy not available. Skipping DB connection test.")
        return

    from app.db.session import get_engine, dispose_engine
    from app.config import load_config
    from sqlalchemy import text

    try:
        config = load_config()
    except Exception as e:
        print(f"Skipping DB connection test: config unavailable. {e}")
        return

    db_url = config.database_url
    if not db_url:
        print("Skipping DB connection test: DATABASE_URL not set in environment.")
        return
        
    if "memory" in db_url.lower():
        print("Skipping DB connection test: Using in-memory database, which is temporary.")
        return

    try:
        engine = get_engine(db_url)
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            val = result.scalar()
            print(f"Connection successful. SELECT 1 returned: {val}")
    except Exception as e:
        print(f"Failed to connect to database: {e}")
    finally:
        await dispose_engine()

if __name__ == "__main__":
    asyncio.run(main())
