import asyncio
import sys
import os
from typing import Optional
from pathlib import Path

# Ensure root is in path
sys.path.insert(0, str(Path(__file__).parent.parent))

async def main():
    try:
        import langgraph
        import sqlalchemy
        import aiosqlite
        from app.db.session import get_engine, get_session_factory
        from app.db.models import Base
        from app.tools.read_application_memory import ReadApplicationMemoryTool
        from app.tools.save_application_note import SaveApplicationNoteTool, SaveApplicationNoteInput
        from app.graphs.read_memory_graph import create_read_memory_graph
        from app.graphs.workflow_runner import WorkflowRunner
        from app.agent.jobhunter_agent import JobHunterAgent
        from app.agent.request import AgentRequest
    except ImportError as e:
        print(f"Skipping e2e read memory debug due to missing dependency: {e}")
        sys.exit(0)

    print("--- Running E2E Read Memory ---")
    engine = get_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    factory = get_session_factory("sqlite+aiosqlite:///:memory:")
    session = factory()
    
    # 1. Setup Data
    from app.ai.extraction import ApplicationExtraction
    save_tool = SaveApplicationNoteTool(factory)
    from app.memory.context_resolver import ContextResolution
    await save_tool.execute(SaveApplicationNoteInput(
        user_id="u1", chat_id="c1", message_id="m0", raw_text="Steel Door Engineer",
        extraction=ApplicationExtraction(company_name="Steel Door", confidence=1.0, role_title="Engineer", evidence=["contact Jordan"]),
        resolved_context=ContextResolution(company="Steel Door", source="extracted", needs_clarification=False)
    ))
    
    # 2. Test Read
    read_tool = ReadApplicationMemoryTool(factory)
    graph = create_read_memory_graph(read_tool)
    runner = WorkflowRunner(graph)
    
    class MockRouter:
        async def route_async(self, text: str, routing_context: Optional[dict] = None):
            from app.ai.router import RouteResult
            return RouteResult(intent="read_memory", confidence=1.0)
            
    agent = JobHunterAgent(read_memory_runner=runner, router=MockRouter())
    
    req = AgentRequest(
        user_id="u1",
        chat_id="c1",
        message_id="m1",
        text="What do we know about Steel Door?"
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
    
    if "Steel Door" in output_text and "Engineer" in output_text:
        print("\nSUCCESS: Successfully retrieved memory for Steel Door.")
    else:
        print("\nFAILED: Output missing expected facts.")
        sys.exit(1)
        
    await session.close()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

if __name__ == '__main__':
    asyncio.run(main())
