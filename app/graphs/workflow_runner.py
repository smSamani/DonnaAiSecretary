import uuid
from typing import Optional, Dict, Any, Tuple
from app.agent.result import SAFE_AGENT_FAILURE_TEXT
from app.graphs.base import BaseGraphState
from app.logging import get_logger, log_request

logger = get_logger(__name__)

class WorkflowRunner:
    def __init__(self, graph_app: Any):
        self.graph_app = graph_app

    async def start(self, state: BaseGraphState, thread_id: Optional[str] = None) -> Tuple[str, str, BaseGraphState]:
        """
        Starts a workflow. Returns (status, thread_id, final_state)
        Status can be 'completed', 'needs_user_input', 'failed'
        """
        if not thread_id:
            thread_id = str(uuid.uuid4())
            
        config = {"configurable": {"thread_id": thread_id}}
        user_id = state.get("user_id", "anon") if isinstance(state, dict) else getattr(state, "user_id", "anon")
        
        try:
            if hasattr(self.graph_app, "ainvoke"):
                final_state = await self.graph_app.ainvoke(state, config)
            else:
                final_state = self.graph_app.invoke(state, config)
                
            status = self._map_output(final_state)
            log_request(logger, thread_id, user_id, "start_workflow", "workflow", status)
            return status, thread_id, final_state
            
        except Exception:
            logger.error("Workflow %s failed safely during start.", thread_id)
            log_request(logger, thread_id, user_id, "start_workflow", "workflow", "failed", error_summary=SAFE_AGENT_FAILURE_TEXT)
            safe_error = SAFE_AGENT_FAILURE_TEXT
            return "failed", thread_id, {"errors": [safe_error]}

    async def resume(self, thread_id: str, resume_value: Any, user_id: str = "anon") -> Tuple[str, str, BaseGraphState]:
        """
        Resumes an interrupted workflow. Returns (status, thread_id, final_state)
        """
        config = {"configurable": {"thread_id": thread_id}}
        try:
            # We inject the resume_value into the state and re-invoke
            # (Works for simple graphs where nodes check for resume_value)
            state_update = {"resume_value": resume_value}
            
            if hasattr(self.graph_app, "ainvoke"):
                final_state = await self.graph_app.ainvoke(state_update, config)
            else:
                final_state = self.graph_app.invoke(state_update, config)
                
            status = self._map_output(final_state)
            log_request(logger, thread_id, user_id, "resume_workflow", "workflow", status)
            return status, thread_id, final_state
            
        except Exception:
            logger.error("Workflow %s failed safely during resume.", thread_id)
            log_request(logger, thread_id, user_id, "resume_workflow", "workflow", "failed", error_summary=SAFE_AGENT_FAILURE_TEXT)
            safe_error = SAFE_AGENT_FAILURE_TEXT
            return "failed", thread_id, {"errors": [safe_error]}

    def _map_output(self, final_state: BaseGraphState) -> str:
        # Some LangGraph versions might return state diffs or full state
        # We assume final_state is a dict containing 'needs_user_input'
        if isinstance(final_state, dict) and final_state.get("needs_user_input"):
            return "needs_user_input"
        return "completed"
