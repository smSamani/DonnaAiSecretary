#!/usr/bin/env python3
import asyncio
import sys
import uuid
import os
from pathlib import Path

root_dir = str(Path(__file__).parent.parent)
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

try:
    from app.graphs.checkpointing import get_checkpoint_saver
    from app.graphs.base import BaseGraphState
    from app.graphs.workflow_runner import WorkflowRunner
    from app.graphs.reminder_graph import create_reminder_graph
    from app.tools.create_reminder import CreateReminderTool
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
except ImportError as e:
    print(f"Skipping graph checkpoint debug due to missing dependency: {e}")
    sys.exit(0)

async def main():
    print("--- Testing Graph Checkpoint & Resume ---")
    
    from app.config import load_config
    config = load_config()
    db_url = config.database_url
    if not db_url:
        print("DATABASE_URL not set in config.")
        sys.exit(1)

    engine = get_engine(db_url)
    if "sqlite" in db_url:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            
    factory = get_session_factory(db_url)
    session = factory()
    
    tool = CreateReminderTool(factory)
    
    async with get_checkpoint_saver() as checkpointer:
        app1 = create_reminder_graph(tool, checkpointer=checkpointer)
        runner1 = WorkflowRunner(app1)
        
        state: BaseGraphState = {
            "user_id": "u1", "chat_id": "c1", "message_id": "m1", 
            "text": "Remind me to call Steel Door",
            "memory_snapshot": {"active_company": "Steel Door"},
            "tool_input": {"company_name": "Steel Door", "task": "call"}
        }
        
        print("Starting graph...")
        status, thread_id, out = await runner1.start(state)
        print(f"Status: {status}")
        print(f"Interrupt Type: {out.get('interrupt_type')}")
        
        print("Resuming graph with time...")
        app2 = create_reminder_graph(tool, checkpointer=checkpointer)
        runner2 = WorkflowRunner(app2)
        
        status2, thread_id2, out2 = await runner2.resume(thread_id, "2026-07-07T10:00:00+00:00")
        print(f"Status: {status2}")
        print(f"Interrupt Type: {out2.get('interrupt_type')}")
        
        print("Resuming graph with confirmation...")
        app3 = create_reminder_graph(tool, checkpointer=checkpointer)
        runner3 = WorkflowRunner(app3)
        
        status3, thread_id3, out3 = await runner3.resume(thread_id2, "yes")
        print(f"Status: {status3}")
        print(f"Success: {out3.get('tool_result', {}).get('success')}")

    await session.close()
    
if __name__ == "__main__":
    asyncio.run(main())
