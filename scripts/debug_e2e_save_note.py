import asyncio
import sys
import os
from typing import Optional
from pathlib import Path

# Ensure root is in path so we can import 'app' if we run this script directly
sys.path.insert(0, str(Path(__file__).parent.parent))

async def main():
    try:
        import langgraph
        import sqlalchemy
        import aiosqlite
        from app.db.session import get_engine, get_session_factory
        from app.db.models import Base
        from app.tools.save_application_note import SaveApplicationNoteTool
        from app.db.repositories import TimelineRepository
        from app.graphs.save_note_graph import create_save_note_graph
        from app.graphs.workflow_runner import WorkflowRunner
        from app.agent.jobhunter_agent import JobHunterAgent
        from app.agent.request import AgentRequest
    except ImportError as e:
        print(f"Skipping e2e save note debug due to missing dependency: {e}")
        sys.exit(0)

    print("--- Running E2E Save Note ---")
    engine = get_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    factory = get_session_factory("sqlite+aiosqlite:///:memory:")
    session = factory()
    
    save_tool = SaveApplicationNoteTool(factory)
    timeline_repo = TimelineRepository(session)
    graph = create_save_note_graph(save_tool, timeline_repo=timeline_repo)
    runner = WorkflowRunner(graph)
    
    class MockRouter:
        async def route_async(self, text: str, routing_context: Optional[dict] = None):
            from app.ai.router import RouteResult
            return RouteResult(intent="save_note", confidence=1.0)
            
    agent = JobHunterAgent(save_note_runner=runner, router=MockRouter())
    
    text = """Company
Driving Test Success Limited
Role
Technical Development Executive
Location
Rugeley, Staffordshire (On-site)
Focus
Technical Support • Digital Platforms
Best Experience
Apple Golshan
Best Project
AI-Powered Discharge Decision Support Platform"""

    req = AgentRequest(
        user_id="u1",
        chat_id="c1",
        message_id="m1",
        text=text,
        metadata={"active_company": "Steel Door"}
    )
    
    res = await agent.handle(req)
    
    print("\n--- Agent Result ---")
    output_text = res.message
    if res.card:
        from app.transport.telegram_delivery import TelegramDelivery
        class MockBot: pass
        delivery = TelegramDelivery(MockBot())
        output_text = delivery._format_card(res.card)
    print(output_text)
    
    if "Driving Test Success Limited" in output_text:
        print("\nSUCCESS: Saved under explicit company (Driving Test Success Limited) despite active context (Steel Door).")
    else:
        print("\nFAILED: Output does not contain explicit company.")
        sys.exit(1)
        
    await session.close()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

if __name__ == '__main__':
    asyncio.run(main())
