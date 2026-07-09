import unittest
import asyncio

try:
    import langgraph
    from langgraph.graph import StateGraph, END
    from app.graphs.base import BaseGraphState
    from app.graphs.workflow_runner import WorkflowRunner
    from app.graphs.checkpointing import get_checkpoint_saver
    LANGGRAPH_AVAILABLE = True
except ImportError:
    LANGGRAPH_AVAILABLE = False

@unittest.skipUnless(LANGGRAPH_AVAILABLE, "LangGraph missing")
class TestWorkflowRunner(unittest.IsolatedAsyncioTestCase):
    async def test_start_and_resume(self):
        def test_node(state: BaseGraphState):
            # A dummy node that interrupts if no resume_value
            if not state.get("resume_value"):
                return {"needs_user_input": True, "interrupt_type": "test"}
            else:
                return {"needs_user_input": False, "text": "Resumed: " + str(state["resume_value"])}

        workflow = StateGraph(BaseGraphState)
        workflow.add_node("test_node", test_node)
        workflow.set_entry_point("test_node")
        
        async with get_checkpoint_saver() as checkpointer:
            app = workflow.compile(checkpointer=checkpointer)
            runner = WorkflowRunner(app)
            
            # Start
            status, thread_id, state = await runner.start({"text": "Init"})
            self.assertEqual(status, "needs_user_input")
            self.assertTrue(state.get("needs_user_input"))
            self.assertEqual(state.get("interrupt_type"), "test")
            
            # Resume
            r_status, r_thread_id, r_state = await runner.resume(thread_id, "foo")
            self.assertEqual(r_thread_id, thread_id)
            self.assertEqual(r_status, "completed")
            self.assertEqual(r_state.get("text"), "Resumed: foo")
            self.assertFalse(r_state.get("needs_user_input"))

if __name__ == '__main__':
    unittest.main()
