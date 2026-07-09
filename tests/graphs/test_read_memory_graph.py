import unittest
import asyncio
import uuid
from datetime import datetime, timezone

try:
    import aiosqlite
    import sqlalchemy
    import langgraph
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base, Job
    from app.tools.read_application_memory import ReadApplicationMemoryTool
    from app.graphs.read_memory_graph import create_read_memory_graph
    from app.graphs.base import BaseGraphState
    from app.graphs.workflow_runner import WorkflowRunner
    GRAPH_TESTING_AVAILABLE = True
except ImportError:
    GRAPH_TESTING_AVAILABLE = False

@unittest.skipUnless(GRAPH_TESTING_AVAILABLE, "SQLAlchemy or LangGraph missing")
class TestReadMemoryGraph(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = get_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.factory = get_session_factory("sqlite+aiosqlite:///:memory:")
        self.session = self.factory()

        # Seed job
        job = Job(
            id=uuid.uuid4(),
            company_name="Steel Door",
            role_title="Engineer",
            status="applied",
            created_at=datetime.now(timezone.utc)
        )
        self.session.add(job)
        await self.session.commit()

    async def asyncTearDown(self):
        await self.session.close()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

    async def test_read_clear_target(self):
        from app.graphs.checkpointing import get_checkpoint_saver
        tool = ReadApplicationMemoryTool(self.factory)
        async with get_checkpoint_saver() as checkpointer:
            app = create_read_memory_graph(tool, checkpointer=checkpointer)
            runner = WorkflowRunner(app)

            state: BaseGraphState = {
                "user_id": "u1", "chat_id": "c1", "message_id": "m1", 
                "text": "What do I know about Steel Door?",
                "tool_input": {"target_company_hint": "Steel Door"}
            }

            status, thread_id, out = await runner.start(state)
            self.assertEqual(status, "completed")
            self.assertTrue(out["tool_result"]["success"])
            self.assertEqual(out["tool_result"]["company_name"], "Steel Door")

    async def test_ambiguous_target_interrupts(self):
        from app.graphs.checkpointing import get_checkpoint_saver
        tool = ReadApplicationMemoryTool(self.factory)
        async with get_checkpoint_saver() as checkpointer:
            app = create_read_memory_graph(tool, checkpointer=checkpointer)
            runner = WorkflowRunner(app)

            state: BaseGraphState = {
                "user_id": "u1", "chat_id": "c1", "message_id": "m1", 
                "text": "What do I know about it?",
                "tool_input": {}
            }

            status, thread_id, out = await runner.start(state)
            self.assertEqual(status, "needs_user_input")
            self.assertEqual(out["interrupt_type"], "missing_company_or_job")

            status2, thread_id2, out2 = await runner.resume(thread_id, "Steel Door")
            self.assertEqual(status2, "completed")
            self.assertTrue(out2["tool_result"]["success"])

    async def test_no_memory_exists(self):
        from app.graphs.checkpointing import get_checkpoint_saver
        tool = ReadApplicationMemoryTool(self.factory)
        async with get_checkpoint_saver() as checkpointer:
            app = create_read_memory_graph(tool, checkpointer=checkpointer)
            runner = WorkflowRunner(app)

            state: BaseGraphState = {
                "user_id": "u1", "chat_id": "c1", "message_id": "m1", 
                "text": "What do I know about Missing Corp?",
                "tool_input": {"target_company_hint": "Missing Corp"}
            }

            status, thread_id, out = await runner.start(state)
            self.assertEqual(status, "completed")
            self.assertFalse(out["tool_result"]["success"])
            self.assertIn("No saved information found", out["text"])

if __name__ == '__main__':
    unittest.main()
