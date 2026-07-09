import unittest
import asyncio

try:
    import langgraph
    import aiosqlite
    import sqlalchemy
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.tools.save_application_note import SaveApplicationNoteTool
    from app.db.repositories import TimelineRepository
    from app.graphs.save_note_graph import create_save_note_graph
    from app.graphs.workflow_runner import WorkflowRunner
    from app.agent.jobhunter_agent import JobHunterAgent
    from app.agent.request import AgentRequest
    E2E_AVAILABLE = True
except ImportError:
    E2E_AVAILABLE = False

@unittest.skipUnless(E2E_AVAILABLE, "Missing dependencies")
class TestSaveNoteE2E(unittest.IsolatedAsyncioTestCase):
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

    async def test_e2e_explicit_company_overrides_active(self):
        save_tool = SaveApplicationNoteTool(self.factory)
        timeline_repo = TimelineRepository(self.session)
        graph = create_save_note_graph(save_tool, timeline_repo=timeline_repo)
        runner = WorkflowRunner(graph)
        agent = JobHunterAgent(save_note_runner=runner, use_donna_graph=False)

        text = "Company\nDriving Test Success Limited\nRole\nTechnical Development Executive"
        
        req = AgentRequest(
            user_id="u1",
            chat_id="c1",
            message_id="m1",
            text=text,
            metadata={"active_company": "Steel Door"}
        )
        
        res = await agent.handle(req)
        self.assertTrue(res.success)
        
        # Verify it saved under explicit target
        self.assertIn("Driving Test Success Limited", res.message)
        self.assertNotIn("Steel Door", res.message)
        
        # Verify idempotency by sending same request again
        res2 = await agent.handle(req)
        self.assertTrue(res2.success)
        self.assertEqual(res.message, res2.message)

if __name__ == '__main__':
    unittest.main()
