import unittest
import asyncio

try:
    from langgraph.checkpoint.memory import MemorySaver
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    
    from app.tools.save_application_note import SaveApplicationNoteTool
    from app.tools.create_reminder import CreateReminderTool
    from app.tools.reminder_actions import ReminderActionTool
    from app.tools.read_application_memory import ReadApplicationMemoryTool
    
    from app.graphs.save_note_graph import create_save_note_graph
    from app.graphs.reminder_graph import create_reminder_graph
    from app.graphs.reminder_action_graph import create_reminder_action_graph
    from app.graphs.read_memory_graph import create_read_memory_graph
    from app.graphs.workflow_runner import WorkflowRunner
    
    GRAPH_TESTING_AVAILABLE = True
except ImportError:
    GRAPH_TESTING_AVAILABLE = False

@unittest.skipUnless(GRAPH_TESTING_AVAILABLE, "SQLAlchemy or LangGraph missing")
class TestGraphWorkflowsIntegration(unittest.IsolatedAsyncioTestCase):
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

    async def test_all_graphs_can_run(self):
        checkpointer = MemorySaver()
        runner_save = WorkflowRunner(create_save_note_graph(SaveApplicationNoteTool(self.factory), checkpointer=checkpointer))
        runner_rem = WorkflowRunner(create_reminder_graph(CreateReminderTool(self.factory), checkpointer=checkpointer))
        runner_act = WorkflowRunner(create_reminder_action_graph(ReminderActionTool(self.factory), checkpointer=checkpointer))
        runner_read = WorkflowRunner(create_read_memory_graph(ReadApplicationMemoryTool(self.factory), checkpointer=checkpointer))
        
        s1, t1, o1 = await runner_save.start({
            "user_id": "u1", "chat_id": "c1", "message_id": "m1", "text": "Save note",
            "tool_input": {"company_name": "Steel Door"}
        })
        self.assertEqual(s1, "completed")
        self.assertTrue(o1["tool_result"]["success"])
        
        s2, t2, o2 = await runner_read.start({
            "user_id": "u1", "chat_id": "c1", "message_id": "m2", "text": "Read memory",
            "tool_input": {"target_company_hint": "Steel Door"}
        })
        self.assertEqual(s2, "completed")
        self.assertEqual(o2["tool_result"]["company_name"], "Steel Door")
        
        s3, t3, o3 = await runner_rem.start({
            "user_id": "u1", "chat_id": "c1", "message_id": "m3", "text": "Remind me",
            "tool_input": {"company_name": "Steel Door", "task": "call"}
        })
        self.assertEqual(s3, "needs_user_input")
        
if __name__ == '__main__':
    unittest.main()
