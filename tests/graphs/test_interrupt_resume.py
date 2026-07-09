import unittest
import asyncio

try:
    from langgraph.checkpoint.memory import MemorySaver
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
class TestInterruptResume(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = get_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.factory = get_session_factory("sqlite+aiosqlite:///:memory:")
        self.session = self.factory()
        self.tool = CreateReminderTool(self.factory)
        self.checkpointer = MemorySaver()

    async def asyncTearDown(self):
        await self.session.close()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

    async def test_resume_after_recompilation(self):
        app1 = create_reminder_graph(self.tool, checkpointer=self.checkpointer)
        runner1 = WorkflowRunner(app1)

        state: BaseGraphState = {
            "user_id": "u1", "chat_id": "c1", "message_id": "m1", 
            "text": "Remind me to call Steel Door",
            "memory_snapshot": {"active_company": "Steel Door"},
            "tool_input": {"company_name": "Steel Door", "task": "call"}
        }

        status, thread_id, out = await runner1.start(state)
        self.assertEqual(status, "needs_user_input")
        self.assertEqual(out["interrupt_type"], "missing_reminder_time")
        
        app2 = create_reminder_graph(self.tool, checkpointer=self.checkpointer)
        runner2 = WorkflowRunner(app2)
        
        status2, thread_id2, out2 = await runner2.resume(thread_id, "tomorrow at 10")
        self.assertEqual(status2, "needs_user_input")
        self.assertEqual(out2["interrupt_type"], "reminder_confirmation")

if __name__ == '__main__':
    unittest.main()
