import unittest
import asyncio
import datetime

try:
    import langgraph
    import aiosqlite
    import sqlalchemy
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
    E2E_AVAILABLE = True
except ImportError:
    E2E_AVAILABLE = False

@unittest.skipUnless(E2E_AVAILABLE, "Missing dependencies")
class TestReplyContextE2E(unittest.IsolatedAsyncioTestCase):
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

    async def test_e2e_reply_context(self):
        checkpointer = MemorySaver()
        timeline_repo = TimelineRepository(self.session)
        rem_repo = ReminderRepository(self.session)
        
        reminder_tool = CreateReminderTool(self.factory)
        graph_create = create_reminder_graph(reminder_tool, timeline_repo=timeline_repo, checkpointer=checkpointer)
        runner_create = WorkflowRunner(graph_create)
        
        action_tool = ReminderActionTool(self.factory)
        graph_action = create_reminder_action_graph(action_tool, timeline_repo=timeline_repo, checkpointer=checkpointer)
        runner_action = WorkflowRunner(graph_action)
        
        agent = JobHunterAgent(
            create_reminder_runner=runner_create,
            reminder_action_runner=runner_action,
            use_donna_graph=False,
        )

        # 1. Reply to Note
        req1 = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m1",
            text="Remind me about this tomorrow at 9",
            metadata={
                "reply_company": "Driving Test",
                "active_company": "Steel Door" # Reply should win
            }
        )
        res1 = await agent.handle(req1)
        self.assertEqual(res1.metadata.get("interrupt_type"), "reminder_confirmation")
        
        req1_conf = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m2",
            text="yes",
            metadata={"resume_thread_id": res1.metadata["thread_id"]}
        )
        res1_final = await agent.handle(req1_conf)
        res1_output = res1_final.message
        if res1_final.card:
            from app.transport.telegram_delivery import TelegramDelivery
            class MockBot: pass
            res1_output = TelegramDelivery(MockBot())._format_card(res1_final.card)
        self.assertTrue(res1_final.success)
        self.assertIn("Driving Test", res1_output)
        self.assertNotIn("Steel Door", res1_output)

        # 2. Reply to Reminder
        async with self.factory() as seed_session:
            async with seed_session.begin():
                rem = await ReminderRepository(seed_session).create_reminder(
                    task="Test Reminder",
                    reminder_at=datetime.datetime.now(datetime.timezone.utc),
                )
        req2 = AgentRequest(
            user_id="u1", chat_id="c1", message_id="m3",
            text="mark done",
            metadata={"reply_reminder_id": rem.id}
        )
        res2 = await agent.handle(req2)
        res2_output = res2.message
        if res2.card:
            from app.transport.telegram_delivery import TelegramDelivery
            class MockBot: pass
            res2_output = TelegramDelivery(MockBot())._format_card(res2.card)
        self.assertTrue(res2.success)
        self.assertIn("Reminder completed", res2_output)
        
        # Verify DB
        async with self.factory() as verify_session:
            rem_db = await ReminderRepository(verify_session).get_reminder(rem.id)
            self.assertEqual(rem_db.status, "done")

if __name__ == '__main__':
    unittest.main()
