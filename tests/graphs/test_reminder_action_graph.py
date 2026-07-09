import unittest
import asyncio
import uuid
from datetime import datetime, timezone

try:
    import aiosqlite
    import sqlalchemy
    import langgraph
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base, Reminder
    from app.tools.reminder_actions import ReminderActionTool
    from app.graphs.reminder_action_graph import create_reminder_action_graph
    from app.graphs.base import BaseGraphState
    from app.graphs.workflow_runner import WorkflowRunner
    GRAPH_TESTING_AVAILABLE = True
except ImportError:
    GRAPH_TESTING_AVAILABLE = False

@unittest.skipUnless(GRAPH_TESTING_AVAILABLE, "SQLAlchemy or LangGraph missing")
class TestReminderActionGraph(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = get_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.factory = get_session_factory("sqlite+aiosqlite:///:memory:")
        self.session = self.factory()

        # Seed reminder
        self.rem_id = str(uuid.uuid4())
        rem = Reminder(
            id=uuid.UUID(self.rem_id),
            task="Follow up",
            reminder_at=datetime.now(timezone.utc),
            status="pending",
            created_at=datetime.now(timezone.utc)
        )
        self.session.add(rem)
        await self.session.commit()

    async def asyncTearDown(self):
        await self.session.close()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

    async def test_mark_done_works_without_interrupt(self):
        from app.graphs.checkpointing import get_checkpoint_saver
        tool = ReminderActionTool(self.factory)
        async with get_checkpoint_saver() as checkpointer:
            app = create_reminder_action_graph(tool, checkpointer=checkpointer)
            runner = WorkflowRunner(app)

            state: BaseGraphState = {
                "user_id": "u1", "chat_id": "c1", "message_id": "m1", "text": "mark done",
                "card_payload": {"reminder_id": self.rem_id},
                "tool_input": {"action_type": "mark_done"}
            }

            status, thread_id, out = await runner.start(state)
            self.assertEqual(status, "completed")
            self.assertTrue(out["tool_result"]["success"])
            self.assertEqual(out["tool_result"]["action_performed"], "mark_done")

    async def test_cancel_requires_confirmation(self):
        from app.graphs.checkpointing import get_checkpoint_saver
        tool = ReminderActionTool(self.factory)
        async with get_checkpoint_saver() as checkpointer:
            app = create_reminder_action_graph(tool, checkpointer=checkpointer)
            runner = WorkflowRunner(app)

            state: BaseGraphState = {
                "user_id": "u1", "chat_id": "c1", "message_id": "m1", "text": "cancel it",
                "memory_snapshot": {"active_reminders": [self.rem_id]},
                "tool_input": {"action_type": "cancel"}
            }

            status, thread_id, out = await runner.start(state)
            self.assertEqual(status, "needs_user_input")
            self.assertEqual(out["interrupt_type"], "destructive_action_confirmation")

            status2, thread_id2, out2 = await runner.resume(thread_id, "yes")
            self.assertEqual(status2, "completed")
            self.assertTrue(out2["tool_result"]["success"])
            self.assertEqual(out2["tool_result"]["action_performed"], "cancel")

    async def test_ambiguous_target_interrupts(self):
        from app.graphs.checkpointing import get_checkpoint_saver
        tool = ReminderActionTool(self.factory)
        async with get_checkpoint_saver() as checkpointer:
            app = create_reminder_action_graph(tool, checkpointer=checkpointer)
            runner = WorkflowRunner(app)

            state: BaseGraphState = {
                "user_id": "u1", "chat_id": "c1", "message_id": "m1", "text": "cancel it",
                "memory_snapshot": {"active_reminders": [self.rem_id, str(uuid.uuid4())]}, # Ambiguous
                "tool_input": {"action_type": "cancel"}
            }

            status, thread_id, out = await runner.start(state)
            self.assertEqual(status, "needs_user_input")
            self.assertEqual(out["interrupt_type"], "ambiguous_reminder_target")

            # User provides target
            status2, thread_id2, out2 = await runner.resume(thread_id, self.rem_id)
            # Should now hit destructive confirmation
            self.assertEqual(status2, "needs_user_input")
            self.assertEqual(out2["interrupt_type"], "destructive_action_confirmation")

            status3, thread_id3, out3 = await runner.resume(thread_id2, "yes")
            self.assertEqual(status3, "completed")
            self.assertTrue(out3["tool_result"]["success"])

if __name__ == '__main__':
    unittest.main()
