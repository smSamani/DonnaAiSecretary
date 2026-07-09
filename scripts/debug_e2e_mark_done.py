import asyncio
import sys
import os
import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

async def main():
    try:
        import langgraph
        import sqlalchemy
        import aiosqlite
        from app.db.session import get_engine, get_session_factory
        from app.db.models import Base
        from app.tools.reminder_actions import ReminderActionTool
        from app.db.repositories import TimelineRepository, ReminderRepository
        from app.graphs.reminder_action_graph import create_reminder_action_graph
        from app.graphs.workflow_runner import WorkflowRunner
        from app.agent.jobhunter_agent import JobHunterAgent
        from app.agent.request import AgentRequest
        from langgraph.checkpoint.memory import MemorySaver
    except ImportError as e:
        print(f"Skipping e2e mark done debug due to missing dependency: {e}")
        sys.exit(0)

    print("--- Running E2E Mark Done ---")
    engine = get_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    factory = get_session_factory("sqlite+aiosqlite:///:memory:")
    session = factory()
    
    # Setup Data
    async with session.begin():
        rem_repo = ReminderRepository(session)
        rem = await rem_repo.create_reminder(
            task="Call Steel Door",
            reminder_at=datetime.datetime.now(datetime.timezone.utc),
        )
    
    checkpointer = MemorySaver()
    action_tool = ReminderActionTool(factory)
    timeline_repo = TimelineRepository(session)
    graph = create_reminder_action_graph(action_tool, timeline_repo=timeline_repo, checkpointer=checkpointer)
    runner = WorkflowRunner(graph)
    
    agent = JobHunterAgent(reminder_action_runner=runner)
    
    print("\n--- Testing Mark Done ---")
    req = AgentRequest(
        user_id="u1", chat_id="c1", message_id="m1",
        text=f"callback: agent:rem:done:{rem.id}"
    )
    res = await agent.handle(req)
    output_text = res.message
    if res.card:
        from app.transport.telegram_delivery import TelegramDelivery
        class MockBot: pass
        output_text = TelegramDelivery(MockBot())._format_card(res.card)
    
    if "Reminder completed" in output_text:
        print("SUCCESS: Mark Done successful.")
    else:
        print("FAILED: Mark Done failed.")
        print(output_text)
        sys.exit(1)
        
    print("\n--- Testing Idempotency ---")
    res_dup = await agent.handle(req)
    output_dup = res_dup.message
    if res_dup.card:
        from app.transport.telegram_delivery import TelegramDelivery
        class MockBot: pass
        output_dup = TelegramDelivery(MockBot())._format_card(res_dup.card)
    if "Reminder completed" in output_dup:
        print("SUCCESS: Idempotency handled.")
    else:
        print("FAILED: Idempotency broke.")
        print(output_dup)
        sys.exit(1)
        
    # Check Timeline history
    history = await timeline_repo.find_recent(user_id="u1", chat_id="c1")
    if any(item.turn_type == "reminder_action" for item in history):
        print("SUCCESS: Action history recorded.")
    else:
        print("FAILED: Action history missing.")
        sys.exit(1)
        
    await session.close()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

if __name__ == '__main__':
    asyncio.run(main())
