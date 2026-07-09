from typing import Dict, Any, Optional

try:
    from langgraph.graph import StateGraph, END
    LANGGRAPH_AVAILABLE = True
except ImportError:
    StateGraph = object
    END = "END"
    LANGGRAPH_AVAILABLE = False

from app.graphs.base import BaseGraphState
from app.tools.reminder_actions import ReminderActionInput

def create_reminder_action_graph(action_tool, timeline_repo=None, checkpointer=None):
    if not LANGGRAPH_AVAILABLE:
        return None

    workflow = StateGraph(BaseGraphState)

    def parse_action_intent(state: BaseGraphState):
        if state.get("resume_value"):
            interrupt_type = state.get("interrupt_type")
            if interrupt_type == "destructive_action_confirmation":
                if not state.get("tool_input"):
                    state["tool_input"] = {}
                
                if str(state["resume_value"]).lower() in ["confirm", "yes", "y"]:
                    state["tool_input"]["confirmed"] = True
                else:
                    state["tool_input"]["confirmed"] = False
                    
                state["needs_user_input"] = False
                state["interrupt_type"] = None
            elif interrupt_type == "ambiguous_reminder_target":
                if not state.get("tool_input"):
                    state["tool_input"] = {}
                state["tool_input"]["resolved_reminder_id"] = state["resume_value"]
                state["needs_user_input"] = False
                state["interrupt_type"] = None
        return state

    def resolve_target_reminder(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state

        tool_input = state.get("tool_input", {})
        if tool_input.get("resolved_reminder_id"):
            return state 

        cb_payload = state.get("card_payload", {})
        if cb_payload and cb_payload.get("reminder_id"):
            state["tool_input"]["resolved_reminder_id"] = cb_payload["reminder_id"]
            return state

        ctx = state.get("resolved_context", {})
        if ctx and ctx.get("reply_reminder_id"):
            state["tool_input"]["resolved_reminder_id"] = ctx["reply_reminder_id"]
            return state

        memory = state.get("memory_snapshot", {})
        active_reminders = memory.get("active_reminders", [])
        if len(active_reminders) == 1:
            state["tool_input"]["resolved_reminder_id"] = active_reminders[0]
            return state

        return state

    def ask_user_if_ambiguous(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state
            
        tool_input = state.get("tool_input", {})
        if not tool_input.get("resolved_reminder_id"):
            state["needs_user_input"] = True
            state["interrupt_type"] = "ambiguous_reminder_target"
        return state

    def confirm_if_destructive(state: BaseGraphState):
        if state.get("needs_user_input"):
            return state
            
        tool_input = state.get("tool_input", {})
        action_type = tool_input.get("action_type")
        
        if action_type in ["cancel", "delete"]:
            if not tool_input.get("confirmed") and "confirmed" not in tool_input:
                state["needs_user_input"] = True
                state["interrupt_type"] = "destructive_action_confirmation"
        return state

    async def execute_reminder_action_tool(state: BaseGraphState):
        tool_input = state.get("tool_input", {})
        if "confirmed" in tool_input and not tool_input.get("confirmed"):
            state["tool_result"] = {
                "success": False,
                "warnings": ["Action cancelled by user."]
            }
            return state

        inp = ReminderActionInput(
            user_id=state.get("user_id", "default"),
            chat_id=state.get("chat_id", "default"),
            message_id=state.get("message_id", "default"),
            action_type=tool_input.get("action_type", "view_context"),
            callback_reminder_id=tool_input.get("resolved_reminder_id")
        )
        
        out = await action_tool.execute(inp)
        state["tool_result"] = {
            "success": out.success,
            "action_performed": out.action_performed,
            "warnings": out.warnings
        }
        return state

    async def record_before_after(state: BaseGraphState):
        if timeline_repo and state.get("tool_result", {}).get("success"):
            await timeline_repo.record_turn(
                user_id=state.get("user_id", "default"),
                chat_id=state.get("chat_id", "default"),
                message_id=state.get("message_id", "default"),
                turn_type="reminder_action",
                related_job_id=None
            )
        return state

    def build_action_result(state: BaseGraphState):
        return state

    workflow.add_node("parse_action_intent", parse_action_intent)
    workflow.add_node("resolve_target_reminder", resolve_target_reminder)
    workflow.add_node("ask_user_if_ambiguous", ask_user_if_ambiguous)
    workflow.add_node("confirm_if_destructive", confirm_if_destructive)
    workflow.add_node("execute_reminder_action_tool", execute_reminder_action_tool)
    workflow.add_node("record_before_after", record_before_after)
    workflow.add_node("build_action_result", build_action_result)

    workflow.set_entry_point("parse_action_intent")
    workflow.add_edge("parse_action_intent", "resolve_target_reminder")
    workflow.add_edge("resolve_target_reminder", "ask_user_if_ambiguous")

    def route_ambiguous(state: BaseGraphState):
        if state.get("needs_user_input"):
            return END
        return "confirm_if_destructive"

    workflow.add_conditional_edges("ask_user_if_ambiguous", route_ambiguous)

    def route_confirm(state: BaseGraphState):
        if state.get("needs_user_input"):
            return END
        return "execute_reminder_action_tool"

    workflow.add_conditional_edges("confirm_if_destructive", route_confirm)
    
    workflow.add_edge("execute_reminder_action_tool", "record_before_after")
    workflow.add_edge("record_before_after", "build_action_result")
    workflow.add_edge("build_action_result", END)

    return workflow.compile(checkpointer=checkpointer)
