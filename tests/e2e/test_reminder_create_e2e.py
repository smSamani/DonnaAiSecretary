import unittest
import asyncio

try:
    import langgraph
    import aiosqlite
    import sqlalchemy
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.tools.create_reminder import CreateReminderTool
    from app.db.repositories import TimelineRepository, ReminderRepository
    from app.graphs.reminder_graph import create_reminder_graph
    from app.graphs.workflow_runner import WorkflowRunner
    from app.agent.jobhunter_agent import JobHunterAgent
    from app.agent.request import AgentRequest
    from langgraph.checkpoint.memory import MemorySaver
    E2E_AVAILABLE = True
except ImportError:
    E2E_AVAILABLE = False

@unittest.skipUnless(E2E_AVAILABLE, "Missing dependencies")
class TestReminderCreateE2E(unittest.IsolatedAsyncioTestCase):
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

    async def test_e2e_explicit_time_and_missing_time(self):
        checkpointer = MemorySaver()
        reminder_tool = CreateReminderTool(self.factory)
        timeline_repo = TimelineRepository(self.session)
        graph = create_reminder_graph(reminder_tool, timeline_repo=timeline_repo, checkpointer=checkpointer)
        runner = WorkflowRunner(graph)
        agent = JobHunterAgent(create_reminder_runner=runner, use_donna_graph=False)

        # 1. Explicit time
        req1 = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m1",
            text="Remind me to call Steel Door tomorrow at 10",
            metadata={"active_company": "Steel Door"}
        )
        res1 = await agent.handle(req1)
        self.assertEqual(res1.metadata.get("interrupt_type"), "reminder_confirmation")
        
        req1_conf = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m2",
            text="yes",
            metadata={"resume_thread_id": res1.metadata["thread_id"]}
        )
        res1_final = await agent.handle(req1_conf)
        self.assertTrue(res1_final.success)
        self.assertIn("Steel Door", res1_final.message)
        
        # 2. Missing time
        req2 = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m3",
            text="Remind me to call Steel Door"
        )
        res2 = await agent.handle(req2)
        self.assertEqual(res2.metadata.get("interrupt_type"), "missing_reminder_time")
        
        req2_time = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m4",
            text="tomorrow at 10",
            metadata={"resume_thread_id": res2.metadata["thread_id"]}
        )
        res2_conf = await agent.handle(req2_time)
        self.assertEqual(res2_conf.metadata.get("interrupt_type"), "reminder_confirmation")
        
        req2_confirm = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m5",
            text="yes",
            metadata={
                "resume_thread_id": res2.metadata["thread_id"],
                "idempotency_key": "idempotent_123"
            }
        )
        res2_final = await agent.handle(req2_confirm)
        self.assertTrue(res2_final.success)
        self.assertIn("Steel Door", res2_final.message)

        # 3. Idempotent Duplicate Confirmation
        res2_dup = await agent.handle(req2_confirm)
        self.assertTrue(res2_dup.success)
        # Should return the same response
        self.assertEqual(res2_final.message, res2_dup.message)

if __name__ == '__main__':
    unittest.main()
