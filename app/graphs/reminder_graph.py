from typing import Dict, Any, Optional
import datetime

try:
    from langgraph.graph import StateGraph, END
    LANGGRAPH_AVAILABLE = True
except ImportError:
    StateGraph = object
    END = "END"
    LANGGRAPH_AVAILABLE = False

from app.graphs.base import BaseGraphState
from app.memory.context_resolver import ContextResolver
from app.tools.create_reminder import CreateReminderInput

def create_reminder_graph(reminder_tool, timeline_repo=None, checkpointer=None, config=None):
    if not LANGGRAPH_AVAILABLE:
        return None

    workflow = StateGraph(BaseGraphState)

    def load_memory(state: BaseGraphState):
        return state

    async def extract_task_and_time(state: BaseGraphState):
        if state.get("resume_value"):
            interrupt_type = state.get("interrupt_type")
            if interrupt_type == "missing_reminder_time":
                if not state.get("tool_input"):
                    state["tool_input"] = {}
                
                resume_text = str(state["resume_value"])
                parsed_time = None
                from app.utils.time_parser import parse_time
                parsed_time = await parse_time(resume_text, config)
                
                if parsed_time:
                    state["tool_input"]["reminder_time"] = parsed_time.isoformat()
                    state["needs_user_input"] = False
                    state["interrupt_type"] = None
                else:
                    state["needs_user_input"] = True
                    state["interrupt_type"] = "missing_reminder_time"

            elif interrupt_type == "reminder_confirmation":
                state["needs_user_input"] = False
                state["interrupt_type"] = None
                val = str(state["resume_value"]).lower()
                if val in ["confirm", "yes", "y", "ok", "sure", "do it", "save"]:
                    state["tool_input"]["confirmed"] = True
                else:
                    state["tool_input"]["confirmed"] = False
        return state

    def resolve_company_or_job(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state

        tool_input = state.get("tool_input", {})
        extracted_company = tool_input.get("company_name")
        memory = state.get("memory_snapshot", {})
        active_company = memory.get("active_company")
        reply_company = state.get("reply_company")
        
        company, status = ContextResolver.resolve_company(extracted_company, active_company, reply_company)
        state["resolved_context"] = {
            "company": company,
            "status": status
        }
        return state

    def missing_time_interrupt(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state
            
        tool_input = state.get("tool_input", {})
        if not tool_input.get("reminder_time"):
            state["needs_user_input"] = True
            state["interrupt_type"] = "missing_reminder_time"
        return state

    def confirmation_interrupt(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state
            
        tool_input = state.get("tool_input", {})
        if not tool_input.get("confirmed") and "confirmed" not in tool_input:
            state["needs_user_input"] = True
            state["interrupt_type"] = "reminder_confirmation"
        return state

    async def execute_create_reminder_tool(state: BaseGraphState):
        tool_input = state.get("tool_input", {})
        if not tool_input.get("confirmed"):
            state["tool_result"] = {
                "success": False,
                "warnings": ["Reminder creation cancelled by user."]
            }
            return state

        ctx = state.get("resolved_context", {})
        company = ctx.get("company")
        
        reminder_time_val = tool_input.get("reminder_time")
        if isinstance(reminder_time_val, datetime.datetime):
            time_text = reminder_time_val.isoformat()
        else:
            time_text = str(reminder_time_val) if reminder_time_val else None
            
        inp = CreateReminderInput(
            user_id=state.get("user_id", "default"),
            chat_id=state.get("chat_id", "default"),
            message_id=state.get("message_id", "default"),
            task=tool_input.get("task", "Unknown Task"),
            time_text=time_text,
            target_company_hint=company,
            target_job_id=tool_input.get("job_id")
        )
        
        out = await reminder_tool.execute(inp)
        state["tool_result"] = {
            "success": out.success,
            "reminder_id": out.reminder_id,
            "reminder_at_utc": out.reminder_at_utc,
            "display_time": out.display_time,
            "job_id": out.job_id,
            "warnings": out.warnings
        }
        return state

    async def record_timeline_or_action(state: BaseGraphState):
        if timeline_repo and state.get("tool_result", {}).get("success"):
            await timeline_repo.record_turn(
                user_id=state.get("user_id", "default"),
                chat_id=state.get("chat_id", "default"),
                message_id=state.get("message_id", "default"),
                turn_type="create_reminder",
                related_job_id=None
            )
        return state

    def build_reminder_result(state: BaseGraphState):
        return state

    workflow.add_node("load_memory", load_memory)
    workflow.add_node("extract_task_and_time", extract_task_and_time)
    workflow.add_node("resolve_company_or_job", resolve_company_or_job)
    workflow.add_node("missing_time_interrupt", missing_time_interrupt)
    workflow.add_node("confirmation_interrupt", confirmation_interrupt)
    workflow.add_node("execute_create_reminder_tool", execute_create_reminder_tool)
    workflow.add_node("record_timeline_or_action", record_timeline_or_action)
    workflow.add_node("build_reminder_result", build_reminder_result)

    workflow.set_entry_point("load_memory")
    workflow.add_edge("load_memory", "extract_task_and_time")
    workflow.add_edge("extract_task_and_time", "resolve_company_or_job")
    workflow.add_edge("resolve_company_or_job", "missing_time_interrupt")

    def route_missing_time(state: BaseGraphState):
        if state.get("needs_user_input"):
            return END
        return "confirmation_interrupt"

    workflow.add_conditional_edges("missing_time_interrupt", route_missing_time)

    def route_confirmation(state: BaseGraphState):
        if state.get("needs_user_input"):
            return END
        return "execute_create_reminder_tool"

    workflow.add_conditional_edges("confirmation_interrupt", route_confirmation)
    
    workflow.add_edge("execute_create_reminder_tool", "record_timeline_or_action")
    workflow.add_edge("record_timeline_or_action", "build_reminder_result")
    workflow.add_edge("build_reminder_result", END)

    return workflow.compile(checkpointer=checkpointer)
