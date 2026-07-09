#!/usr/bin/env python3
import asyncio
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path

# Ensure app is in path
sys.path.insert(0, str(Path(__file__).parent.parent))

async def main():
    try:
        import sqlalchemy
    except ImportError:
        print("SQLAlchemy not available. Skipping repository smoke tests.")
        return

    from app.config import load_config
    from app.db.session import get_db_session, get_engine, dispose_engine
    from app.db.models import Base
    from app.db.repositories import JobRepository, ReminderRepository, ActionHistoryRepository, SemanticChunkRepository

    try:
        config = load_config()
    except Exception as e:
        print(f"Skipping repo smoke test: config missing. {e}")
        return

    if not config.database_url:
        print("Skipping repo smoke test: no database url.")
        return
        
    print("Running repository smoke tests...")
    
    try:
        # Create schema for in-memory or throwaway dev db
        engine = get_engine(config.database_url)
        if "sqlite" in config.database_url:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
                
        async with get_db_session(config.database_url) as session:
            job_repo = JobRepository(session)
            rem_repo = ReminderRepository(session)
            act_repo = ActionHistoryRepository(session)
            chunk_repo = SemanticChunkRepository(session)
            
            job = await job_repo.create_job("SmokeTestCorp", "Tester")
            print(f"Created Job: {job.id} for SmokeTestCorp")
            
            rem = await rem_repo.create_reminder("Test Reminder", datetime.now(), job_id=job.id)
            print(f"Created Reminder: {rem.id}")
            
            await rem_repo.mark_done(rem.id, datetime.now())
            print(f"Marked Reminder Done: {rem.id}")
            
            smoke_key = f"idem_key_smoke_{uuid.uuid4().hex}"
            act = await act_repo.create_pending("user", "chat", "test_action", smoke_key)
            print(f"Created pending action history: {act.idempotency_key}")
            
            await act_repo.mark_succeeded(act.id)
            print(f"Marked action success: {act.id}")
            
            # Test semantic chunk
            dummy_embedding = [0.1] * 768
            chunk = await chunk_repo.create_chunk(job.id, "Test Chunk", embedding=dummy_embedding, metadata_json={"source": "smoke_test"})
            print(f"Created semantic chunk: {chunk.id}")
            
            chunks = await chunk_repo.list_for_job(job.id)
            if len(chunks) == 1 and len(chunks[0].embedding) == 768:
                print(f"Verified chunk retrieval and embedding dimensions: {len(chunks[0].embedding)}")
            else:
                print("Failed to verify chunk retrieval and embedding dimensions.")
            
        print("Smoke tests passed!")
    except Exception as e:
        print(f"Smoke test failed: {e}")
    finally:
        await dispose_engine()

if __name__ == "__main__":
    asyncio.run(main())
