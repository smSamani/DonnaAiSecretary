import unittest
import asyncio

try:
    import aiosqlite
    import sqlalchemy
    import langgraph
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.tools.create_reminder import CreateReminderTool
    from app.graphs.reminder_graph import create_reminder_graph
    from app.graphs.base import BaseGraphState
    from app.graphs.workflow_runner import WorkflowRunner
    GRAPH_TESTING_AVAILABLE = True
except ImportError:
    GRAPH_TESTING_AVAILABLE = False

@unittest.skipUnless(GRAPH_TESTING_AVAILABLE, "SQLAlchemy or LangGraph missing")
class TestReminderGraphReal(unittest.IsolatedAsyncioTestCase):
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

    async def test_explicit_time_works(self):
        from app.graphs.checkpointing import get_checkpoint_saver
        rem_tool = CreateReminderTool(self.factory)
        
        async with get_checkpoint_saver() as checkpointer:
            app = create_reminder_graph(rem_tool, checkpointer=checkpointer)
            runner = WorkflowRunner(app)

            state: BaseGraphState = {
                "user_id": "u1", "chat_id": "c1", "message_id": "m1", "text": "test",
                "tool_input": {"company_name": "Steel Door", "task": "call", "reminder_time": "2026-08-01T10:00:00+00:00"}
            }

            status, thread_id, out = await runner.start(state)
            self.assertEqual(status, "needs_user_input")
            self.assertEqual(out["interrupt_type"], "reminder_confirmation")

            status2, thread_id2, out2 = await runner.resume(thread_id, "yes")
            self.assertEqual(status2, "completed")
            self.assertTrue(out2["tool_result"]["success"])

    async def test_missing_time_works(self):
        from app.graphs.checkpointing import get_checkpoint_saver
        rem_tool = CreateReminderTool(self.factory)
        
        async with get_checkpoint_saver() as checkpointer:
            app = create_reminder_graph(rem_tool, checkpointer=checkpointer)
            runner = WorkflowRunner(app)

            state: BaseGraphState = {
                "user_id": "u1", "chat_id": "c1", "message_id": "m1", "text": "test",
                "tool_input": {"company_name": "Steel Door", "task": "call"}
            }

            status, thread_id, out = await runner.start(state)
            self.assertEqual(status, "needs_user_input")
            self.assertEqual(out["interrupt_type"], "missing_reminder_time")

            # Provide time
            status2, thread_id2, out2 = await runner.resume(thread_id, "2026-08-01T10:00:00+00:00")
            self.assertEqual(status2, "needs_user_input")
            self.assertEqual(out2["interrupt_type"], "reminder_confirmation")
        
            status3, thread_id3, out3 = await runner.resume(thread_id2, "yes")
            self.assertEqual(status3, "completed")
            self.assertTrue(out3["tool_result"]["success"])
        
    async def test_duplicate_confirmation_is_idempotent(self):
        from app.graphs.checkpointing import get_checkpoint_saver
        rem_tool = CreateReminderTool(self.factory)
        
        async with get_checkpoint_saver() as checkpointer:
            app = create_reminder_graph(rem_tool, checkpointer=checkpointer)
            runner = WorkflowRunner(app)

            state: BaseGraphState = {
                "user_id": "u1", "chat_id": "c1", "message_id": "m1", "text": "test",
                "tool_input": {"company_name": "Steel Door", "task": "call", "reminder_time": "2026-08-01T10:00:00+00:00"}
            }

            status, thread_id, out = await runner.start(state)
            
            # Confirm once
            status2, _, out2 = await runner.resume(thread_id, "yes")
            self.assertEqual(status2, "completed")
            self.assertTrue(out2["tool_result"]["success"])

            # Try to confirm again (should ignore or return completed)
            status3, _, out3 = await runner.resume(thread_id, "yes")
            self.assertEqual(status3, "completed")
            self.assertTrue(out3["tool_result"]["success"])
        
        # we can assert they map to the same tool run implicitly if idempotency works at the tool layer (already tested in Sprint 06)

if __name__ == '__main__':
    unittest.main()
