import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.db.models import Base
from app.config import load_config
from app.graphs.checkpointing import get_checkpoint_saver
from app.graphs.base import BaseGraphState
from app.graphs.workflow_runner import WorkflowRunner
from app.graphs.reminder_graph import create_reminder_graph
from app.tools.create_reminder import CreateReminderTool

async def main():
    config = load_config()
    db_url = config.database_url
    engine = create_async_engine(db_url)
    if "sqlite" in db_url:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            
    factory = async_sessionmaker(engine)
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
        status, thread_id, out = await runner1.start(state)
        app2 = create_reminder_graph(tool, checkpointer=checkpointer)
        runner2 = WorkflowRunner(app2)
        status2, thread_id2, out2 = await runner2.resume(thread_id, "2026-07-07T10:00:00Z")
        app3 = create_reminder_graph(tool, checkpointer=checkpointer)
        runner3 = WorkflowRunner(app3)
        status3, thread_id3, out3 = await runner3.resume(thread_id2, "yes")
        print(f"out3: {out3}")
    await session.close()
    await engine.dispose()
asyncio.run(main())
