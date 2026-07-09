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
        from app.tools.create_reminder import CreateReminderTool
        from app.tools.reminder_actions import ReminderActionTool
        from app.db.repositories import TimelineRepository, ReminderRepository
        from app.graphs.reminder_graph import create_reminder_graph
        from app.graphs.reminder_action_graph import create_reminder_action_graph
        from app.graphs.workflow_runner import WorkflowRunner
        from app.agent.jobhunter_agent import JobHunterAgent
        from app.agent.request import AgentRequest
        from langgraph.checkpoint.memory import MemorySaver
    except ImportError as e:
        print(f"Skipping e2e reply context debug due to missing dependency: {e}")
        sys.exit(0)

    print("--- Running E2E Reply Context ---")
    engine = get_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    factory = get_session_factory("sqlite+aiosqlite:///:memory:")
    session = factory()
    
    checkpointer = MemorySaver()
    timeline_repo = TimelineRepository(session)
    rem_repo = ReminderRepository(session)
    
    reminder_tool = CreateReminderTool(factory)
    graph_create = create_reminder_graph(reminder_tool, timeline_repo=timeline_repo, checkpointer=checkpointer)
    runner_create = WorkflowRunner(graph_create)
    
    action_tool = ReminderActionTool(factory)
    graph_action = create_reminder_action_graph(action_tool, timeline_repo=timeline_repo, checkpointer=checkpointer)
    runner_action = WorkflowRunner(graph_action)
    
    agent = JobHunterAgent(create_reminder_runner=runner_create, reminder_action_runner=runner_action)

    def render_result(result):
        output_text = result.message
        if result.card:
            from app.transport.telegram_delivery import TelegramDelivery
            class MockBot: pass
            output_text = TelegramDelivery(MockBot())._format_card(result.card)
        return output_text
    
    print("\n--- Scenario 1: Reply To Note ---")
    req1 = AgentRequest(
        user_id="u1", chat_id="c1", message_id="m1",
        text="Remind me about this tomorrow at 9",
        metadata={
            "reply_company": "Driving Test Success Limited",
            "active_company": "Steel Door" # Test that reply beats active
        }
    )
    res1 = await agent.handle(req1)
    if res1.metadata and res1.metadata.get("interrupt_type") == "reminder_confirmation":
        req1_conf = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m2",
            text="yes",
            metadata={"resume_thread_id": res1.metadata["thread_id"]}
        )
        res1_final = await agent.handle(req1_conf)
        res1_output = render_result(res1_final)
        if "Driving Test Success Limited" in res1_output:
            print("SUCCESS: Reply to Note preserved context.")
        else:
            print("FAILED: Context mismatch.")
            print(res1_output)
            sys.exit(1)
            
    print("\n--- Scenario 2: Reply To Reminder ---")
    async with factory() as seed_session:
        async with seed_session.begin():
            rem = await ReminderRepository(seed_session).create_reminder(
                task="Test Reminder",
                reminder_at=datetime.datetime.now(datetime.timezone.utc),
            )
    req2 = AgentRequest(
        user_id="u1", chat_id="c1", message_id="m3",
        text="mark done",
        metadata={
            "reply_reminder_id": rem.id
        }
    )
    res2 = await agent.handle(req2)
    res2_output = render_result(res2)
    if "Reminder completed" in res2_output:
        print("SUCCESS: Reply to Reminder marked done correctly.")
    else:
        print("FAILED: Mark Done from reply failed.")
        print(res2_output)
        sys.exit(1)
        
    await session.close()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

if __name__ == '__main__':
    asyncio.run(main())
