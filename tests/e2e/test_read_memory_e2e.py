import unittest
import asyncio

try:
    import langgraph
    import aiosqlite
    import sqlalchemy
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.tools.read_application_memory import ReadApplicationMemoryTool
    from app.tools.save_application_note import SaveApplicationNoteTool, SaveApplicationNoteInput
    from app.ai.extraction import ApplicationExtraction
    from app.graphs.read_memory_graph import create_read_memory_graph
    from app.graphs.workflow_runner import WorkflowRunner
    from app.memory.context_resolver import ContextResolution
    from app.agent.jobhunter_agent import JobHunterAgent
    from app.agent.request import AgentRequest
    E2E_AVAILABLE = True
except ImportError:
    E2E_AVAILABLE = False

@unittest.skipUnless(E2E_AVAILABLE, "Missing dependencies")
class TestReadMemoryE2E(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = get_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.factory = get_session_factory("sqlite+aiosqlite:///:memory:")
        self.session = self.factory()

    async def asyncTearDown(self):
        await self.session.close()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

    async def test_e2e_read_memory_flow(self):
        save_tool = SaveApplicationNoteTool(self.factory)
        await save_tool.execute(SaveApplicationNoteInput(
            user_id="u1", chat_id="c1", message_id="m0",
            raw_text="Steel Door Engineer contact Jordan",
            extraction=ApplicationExtraction(
                company_name="Steel Door",
                confidence=1.0,
                role_title="Engineer",
                evidence=["contact Jordan"],
            ),
            resolved_context=ContextResolution(
                company="Steel Door",
                source="extracted",
                needs_clarification=False,
            ),
        ))
        
        read_tool = ReadApplicationMemoryTool(self.factory)
        graph = create_read_memory_graph(read_tool)
        runner = WorkflowRunner(graph)
        agent = JobHunterAgent(read_memory_runner=runner, use_donna_graph=False)

        req = AgentRequest(
            user_id="u1",
            chat_id="c1",
            message_id="m1",
            text="What do we know about Steel Door?"
        )
        
        res = await agent.handle(req)
        output_text = res.message
        if res.card:
            from app.transport.telegram_delivery import TelegramDelivery
            class MockBot: pass
            output_text = TelegramDelivery(MockBot())._format_card(res.card)

        self.assertTrue(res.success)
        self.assertIn("Steel Door", output_text)
        self.assertIn("Engineer", output_text)

if __name__ == '__main__':
    unittest.main()
