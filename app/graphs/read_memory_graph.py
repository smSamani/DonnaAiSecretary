from typing import Dict, Any, Optional

try:
    from langgraph.graph import StateGraph, END
    LANGGRAPH_AVAILABLE = True
except ImportError:
    StateGraph = object
    END = "END"
    LANGGRAPH_AVAILABLE = False

from app.graphs.base import BaseGraphState
from app.memory.context_resolver import ContextResolver, ContextResolution
from app.tools.read_application_memory import ReadApplicationMemoryInput

def create_read_memory_graph(read_tool, checkpointer=None):
    if not LANGGRAPH_AVAILABLE:
        return None

    workflow = StateGraph(BaseGraphState)

    def normalize_question(state: BaseGraphState):
        if state.get("resume_value"):
            interrupt_type = state.get("interrupt_type")
            if interrupt_type == "missing_company_or_job":
                if not state.get("tool_input"):
                    state["tool_input"] = {}
                state["tool_input"]["target_company_hint"] = state["resume_value"]
                state["needs_user_input"] = False
                state["interrupt_type"] = None
        return state

    def resolve_company_or_job(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state

        tool_input = state.get("tool_input", {})
        target_hint = tool_input.get("target_company_hint")
        
        memory = state.get("memory_snapshot", {})
        active_company = memory.get("active_company")
        
        company, status = ContextResolver.resolve_company(target_hint, active_company)
        
        if status == "ambiguous" or not company:
            state["needs_user_input"] = True
            state["interrupt_type"] = "missing_company_or_job"
        
        state["resolved_context"] = {
            "company": company,
            "status": status
        }
        return state

    async def retrieve_structured_context(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state
            
        ctx = state.get("resolved_context", {})
        company = ctx.get("company")
        
        res_obj = ContextResolution(company=company, source=ctx.get("status", "none"))
        
        inp = ReadApplicationMemoryInput(
            user_id=state.get("user_id", "default"),
            chat_id=state.get("chat_id", "default"),
            question=state.get("text", ""),
            target_company_hint=company,
            resolved_context=res_obj,
            include_semantic=False
        )
        
        out = await read_tool.execute(inp)
        
        state["tool_result"] = {
            "success": out.success,
            "company_name": out.company_name,
            "role_title": out.role_title,
            "facts": out.facts,
            "contacts": out.contacts,
            "open_reminders": out.open_reminders,
            "warnings": out.warnings
        }
        return state

    async def retrieve_semantic_context(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state
        
        tool_result = state.get("tool_result", {})
        if not tool_result.get("success"):
            return state
            
        # Optional: secondary call to retrieve semantic context specifically,
        # but in our tool it can be done in one call.
        # We will assume it was handled or simulate logic here.
        return state

    def compose_answer_payload(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state
            
        tool_result = state.get("tool_result", {})
        if not tool_result.get("success"):
            state["text"] = "No saved information found for that target."
        else:
            state["text"] = f"Found data for {tool_result.get('company_name')}."
            
        return state

    def build_answer_result(state: BaseGraphState):
        return state

    workflow.add_node("normalize_question", normalize_question)
    workflow.add_node("resolve_company_or_job", resolve_company_or_job)
    workflow.add_node("retrieve_structured_context", retrieve_structured_context)
    workflow.add_node("retrieve_semantic_context", retrieve_semantic_context)
    workflow.add_node("compose_answer_payload", compose_answer_payload)
    workflow.add_node("build_answer_result", build_answer_result)

    workflow.set_entry_point("normalize_question")
    workflow.add_edge("normalize_question", "resolve_company_or_job")
    
    def route_resolution(state: BaseGraphState):
        if state.get("needs_user_input"):
            return END
        return "retrieve_structured_context"
        
    workflow.add_conditional_edges("resolve_company_or_job", route_resolution)
    
    workflow.add_edge("retrieve_structured_context", "retrieve_semantic_context")
    workflow.add_edge("retrieve_semantic_context", "compose_answer_payload")
    workflow.add_edge("compose_answer_payload", "build_answer_result")
    workflow.add_edge("build_answer_result", END)

    return workflow.compile(checkpointer=checkpointer)
