from typing import Dict, Any, Optional

try:
    from langgraph.graph import StateGraph, END
    LANGGRAPH_AVAILABLE = True
except ImportError:
    StateGraph = object
    END = "END"
    LANGGRAPH_AVAILABLE = False

from app.graphs.base import BaseGraphState
from app.memory.context_resolver import ContextResolver
from app.tools.save_application_note import SaveApplicationNoteInput

def create_save_note_graph(save_tool, timeline_repo=None, checkpointer=None):
    if not LANGGRAPH_AVAILABLE:
        return None

    workflow = StateGraph(BaseGraphState)

    def load_memory(state: BaseGraphState):
        return state

    def extract_fields(state: BaseGraphState):
        if state.get("resume_value"):
            if not state.get("tool_input"):
                state["tool_input"] = {}
            state["tool_input"]["company_name"] = state["resume_value"]
            state["needs_user_input"] = False
        return state

    def resolve_target(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state
            
        tool_input = state.get("tool_input", {})
        extracted_company = tool_input.get("company_name")
        
        memory = state.get("memory_snapshot", {})
        active_company = memory.get("active_company")
        
        company, status = ContextResolver.resolve_company(extracted_company, active_company)
        
        state["resolved_context"] = {
            "company": company,
            "status": status
        }
        return state

    def detect_company_mismatch(state: BaseGraphState):
        return state

    def ask_clarification_if_needed(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state
            
        ctx = state.get("resolved_context", {})
        if ctx.get("status") == "ambiguous" or not ctx.get("company"):
            state["needs_user_input"] = True
            state["interrupt_type"] = "missing_company_or_job"
            state["warnings"] = state.get("warnings", []) + ["Company target is ambiguous."]
        return state

    async def execute_save_tool(state: BaseGraphState):
        ctx = state.get("resolved_context", {})
        company = ctx.get("company")
        tool_input = state.get("tool_input", {})
        
        from app.ai.extraction import ApplicationExtraction
        from app.memory.context_resolver import ContextResolution
        
        inp = SaveApplicationNoteInput(
            user_id=state.get("user_id", "default"),
            chat_id=state.get("chat_id", "default"),
            message_id=state.get("message_id", "default"),
            raw_text=state.get("text", ""),
            extraction=ApplicationExtraction(
                company_name=company or "",
                role_title=tool_input.get("role_title"),
                location=tool_input.get("location"),
                status=tool_input.get("status"),
                next_action=tool_input.get("next_action"),
                confidence=1.0
            ),
            resolved_context=ContextResolution(
                company=company,
                source=ctx.get("status", "none"),
                needs_clarification=(ctx.get("status") == "ambiguous" or not company)
            )
        )
        
        out = await save_tool.execute(inp)
        state["tool_result"] = {
            "success": out.success,
            "job_id": out.job_id,
            "warnings": out.warnings
        }
        return state

    async def record_timeline_or_action(state: BaseGraphState):
        if timeline_repo and state.get("tool_result", {}).get("success"):
            import uuid
            try:
                job_id = uuid.UUID(state["tool_result"]["job_id"]) if isinstance(state["tool_result"]["job_id"], str) else state["tool_result"]["job_id"]
            except Exception:
                job_id = None
            
            await timeline_repo.record_turn(
                user_id=state["user_id"],
                chat_id=state["chat_id"],
                message_id=state["message_id"],
                turn_type="save_note",
                related_job_id=job_id
            )
        return state

    def build_note_result(state: BaseGraphState):
        return state

    workflow.add_node("load_memory", load_memory)
    workflow.add_node("extract_fields", extract_fields)
    workflow.add_node("resolve_target", resolve_target)
    workflow.add_node("detect_company_mismatch", detect_company_mismatch)
    workflow.add_node("ask_clarification_if_needed", ask_clarification_if_needed)
    workflow.add_node("execute_save_tool", execute_save_tool)
    workflow.add_node("record_timeline_or_action", record_timeline_or_action)
    workflow.add_node("build_note_result", build_note_result)

    workflow.set_entry_point("load_memory")
    workflow.add_edge("load_memory", "extract_fields")
    workflow.add_edge("extract_fields", "resolve_target")
    workflow.add_edge("resolve_target", "detect_company_mismatch")
    workflow.add_edge("detect_company_mismatch", "ask_clarification_if_needed")
    
    def route_clarification(state: BaseGraphState):
        if state.get("needs_user_input"):
            return END
        return "execute_save_tool"

    workflow.add_conditional_edges("ask_clarification_if_needed", route_clarification)
    workflow.add_edge("execute_save_tool", "record_timeline_or_action")
    workflow.add_edge("record_timeline_or_action", "build_note_result")
    workflow.add_edge("build_note_result", END)

    return workflow.compile(checkpointer=checkpointer)
