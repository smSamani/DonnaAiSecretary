import unittest
import asyncio
import datetime

try:
    import langgraph
    import aiosqlite
    import sqlalchemy
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.tools.reminder_actions import ReminderActionTool
    from app.db.repositories import TimelineRepository, ReminderRepository
    from app.graphs.reminder_action_graph import create_reminder_action_graph
    from app.graphs.workflow_runner import WorkflowRunner
    from app.agent.jobhunter_agent import JobHunterAgent
    from app.agent.request import AgentRequest
    from langgraph.checkpoint.memory import MemorySaver
    E2E_AVAILABLE = True
except ImportError:
    E2E_AVAILABLE = False

@unittest.skipUnless(E2E_AVAILABLE, "Missing dependencies")
class TestMarkDoneE2E(unittest.IsolatedAsyncioTestCase):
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

    async def test_e2e_mark_done_flow(self):
        rem_repo = ReminderRepository(self.session)
        rem = await rem_repo.create_reminder(
            task="Call Steel Door",
            reminder_at=datetime.datetime.now(datetime.timezone.utc),
            source_message_id="m0"
        )
        
        checkpointer = MemorySaver()
        action_tool = ReminderActionTool(self.factory)
        timeline_repo = TimelineRepository(self.session)
        graph = create_reminder_action_graph(action_tool, timeline_repo=timeline_repo, checkpointer=checkpointer)
        runner = WorkflowRunner(graph)
        agent = JobHunterAgent(reminder_action_runner=runner, use_donna_graph=False)

        req = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m1",
            text=f"callback: agent:rem:done:{rem.id}"
        )
        res = await agent.handle(req)
        self.assertTrue(res.success)
        self.assertIn("Reminder completed", res.message)
        
        # Idempotency
        res_dup = await agent.handle(req)
        self.assertTrue(res_dup.success)
        self.assertIn("Reminder completed", res_dup.message)

        # Check DB
        rem_id = rem.id
        self.session.expire_all()
        rem_db = await rem_repo.get_reminder(rem_id)
        self.assertEqual(rem_db.status, "done")
        self.assertIsNotNone(rem_db.completed_at)
        
        # Check History
        history = await timeline_repo.find_recent(user_id="u1", chat_id="c1", limit=10)
        self.assertTrue(any(t.turn_type in ["agent_response", "reminder_action", "action_result"] for t in history))

if __name__ == '__main__':
    unittest.main()
