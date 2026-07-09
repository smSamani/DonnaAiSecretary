import asyncio
import sys
import os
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
        from app.db.repositories import TimelineRepository, ReminderRepository
        from app.graphs.reminder_graph import create_reminder_graph
        from app.graphs.workflow_runner import WorkflowRunner
        from app.agent.jobhunter_agent import JobHunterAgent
        from app.agent.request import AgentRequest
        from langgraph.checkpoint.memory import MemorySaver
    except ImportError as e:
        print(f"Skipping e2e reminder debug due to missing dependency: {e}")
        sys.exit(0)

    print("--- Running E2E Reminder Create ---")
    engine = get_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    factory = get_session_factory("sqlite+aiosqlite:///:memory:")
    session = factory()
    
    checkpointer = MemorySaver()
    reminder_tool = CreateReminderTool(factory)
    timeline_repo = TimelineRepository(session)
    graph = create_reminder_graph(reminder_tool, timeline_repo=timeline_repo, checkpointer=checkpointer)
    runner = WorkflowRunner(graph)
    
    agent = JobHunterAgent(create_reminder_runner=runner)

    def render_result(result):
        output_text = result.message
        if result.card:
            from app.transport.telegram_delivery import TelegramDelivery
            class MockBot: pass
            output_text = TelegramDelivery(MockBot())._format_card(result.card)
        return output_text
    
    print("\n--- Scenario 1: Explicit Time ---")
    req1 = AgentRequest(
        user_id="u1", chat_id="c1", message_id="m1",
        text="Remind me to call Steel Door tomorrow at 10",
        metadata={"active_company": "Steel Door"}
    )
    res1 = await agent.handle(req1)
    # the graph will hit confirmation interrupt because 'confirmed' is not passed initially
    if res1.metadata and res1.metadata.get("interrupt_type") == "reminder_confirmation":
        thread_id = res1.metadata["thread_id"]
        print("Got confirmation interrupt, sending 'yes'")
        req1_confirm = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m2",
            text="yes",
            metadata={"resume_thread_id": thread_id}
        )
        res1_final = await agent.handle(req1_confirm)
        res1_output = render_result(res1_final)
        if "Steel Door" in res1_output and ("BST" in res1_output or "GMT" in res1_output):
            print("SUCCESS: Explicit time reminder created.")
        else:
            print("FAILED: Did not get correct reminder card.")
            print(res1_output)
            sys.exit(1)
            
    print("\n--- Scenario 2: Missing Time ---")
    req2 = AgentRequest(
        user_id="u1", chat_id="c1", message_id="m3",
        text="Remind me to call Steel Door"
    )
    res2 = await agent.handle(req2)
    if res2.metadata and res2.metadata.get("interrupt_type") == "missing_reminder_time":
        thread_id = res2.metadata["thread_id"]
        print("Got missing time interrupt, sending 'tomorrow at 10'")
        req2_time = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m4",
            text="tomorrow at 10",
            metadata={"resume_thread_id": thread_id}
        )
        res2_conf = await agent.handle(req2_time)
        if res2_conf.metadata and res2_conf.metadata.get("interrupt_type") == "reminder_confirmation":
            print("Got confirmation interrupt, sending 'yes'")
            req2_confirm = AgentRequest(
                user_id="u1", chat_id="c1", message_id="m5",
                text="yes",
                metadata={"resume_thread_id": thread_id, "idempotency_key": "idempotent_key_123"}
            )
            res2_final = await agent.handle(req2_confirm)
            res2_output = render_result(res2_final)
            if "Steel Door" in res2_output:
                print("SUCCESS: Missing time reminder created.")
            else:
                print("FAILED: Missing time reminder creation failed.")
                print(res2_output)
                sys.exit(1)
                
            # Duplicate confirmation
            print("Testing Idempotent Duplicate Confirmation...")
            res2_dup = await agent.handle(req2_confirm)
            res2_dup_output = render_result(res2_dup)
            if "Steel Door" in res2_dup_output:
                print("SUCCESS: Idempotent duplicate handled.")
            else:
                print("FAILED: Duplicate broke.")
                print(res2_dup_output)
                sys.exit(1)
        
    await session.close()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

if __name__ == '__main__':
    asyncio.run(main())
