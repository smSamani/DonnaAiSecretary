import unittest
import asyncio

try:
    import aiosqlite
    import sqlalchemy
    import langgraph
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.tools.save_application_note import SaveApplicationNoteTool
    from app.db.repositories import TimelineRepository
    from app.graphs.save_note_graph import create_save_note_graph
    from app.graphs.base import BaseGraphState
    from app.graphs.workflow_runner import WorkflowRunner
    GRAPH_TESTING_AVAILABLE = True
except ImportError:
    GRAPH_TESTING_AVAILABLE = False

@unittest.skipUnless(GRAPH_TESTING_AVAILABLE, "SQLAlchemy or LangGraph missing")
class TestSaveNoteGraphReal(unittest.IsolatedAsyncioTestCase):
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

    async def test_explicit_beats_active(self):
        save_tool = SaveApplicationNoteTool(self.factory)
        app = create_save_note_graph(save_tool)
        runner = WorkflowRunner(app)

        # active context = Steel Door
        # input company = Driving Test Success Limited
        # expected save target = Driving Test Success Limited
        state: BaseGraphState = {
            "user_id": "u1", "chat_id": "c1", "message_id": "m1", "text": "",
            "memory_snapshot": {"active_company": "Steel Door"},
            "tool_input": {"company_name": "Driving Test Success Limited"}
        }

        status, thread_id, out = await runner.start(state)
        self.assertEqual(status, "completed")
        self.assertEqual(out["resolved_context"]["company"], "Driving Test Success Limited")
        self.assertTrue(out["tool_result"]["success"])

    async def test_implicit_active_context(self):
        save_tool = SaveApplicationNoteTool(self.factory)
        app = create_save_note_graph(save_tool)
        runner = WorkflowRunner(app)

        # input company missing
        # active context = Steel Door
        # expected target = Steel Door
        state: BaseGraphState = {
            "user_id": "u1", "chat_id": "c1", "message_id": "m1", "text": "",
            "memory_snapshot": {"active_company": "Steel Door"},
            "tool_input": {}
        }

        status, thread_id, out = await runner.start(state)
        self.assertEqual(status, "completed")
        self.assertEqual(out["resolved_context"]["company"], "Steel Door")

    async def test_ambiguous_target(self):
        save_tool = SaveApplicationNoteTool(self.factory)
        app = create_save_note_graph(save_tool)
        runner = WorkflowRunner(app)

        # ambiguous target
        # expected = interrupt/clarification
        state: BaseGraphState = {
            "user_id": "u1", "chat_id": "c1", "message_id": "m1", "text": "",
            "memory_snapshot": {},
            "tool_input": {}
        }

        status, thread_id, out = await runner.start(state)
        self.assertEqual(status, "needs_user_input")
        self.assertTrue(out["needs_user_input"])
        self.assertEqual(out["interrupt_type"], "missing_company_or_job")

        # Resume graph with explicit company
        status2, thread_id2, out2 = await runner.resume(thread_id, "Resumed Company")
        self.assertEqual(status2, "completed")
        self.assertEqual(out2["resolved_context"]["company"], "Resumed Company")
        self.assertTrue(out2["tool_result"]["success"])

if __name__ == '__main__':
    unittest.main()
