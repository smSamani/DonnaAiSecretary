from __future__ import annotations

import hashlib
import json
import logging
import re
import sys
from datetime import datetime
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.agent.result import SAFE_AGENT_FAILURE_TEXT
from app.graphs.agent_tools import AgentToolExecutor, build_langchain_tools, tool_spec_by_name
from app.graphs.donna_graph import _default_checkpointer_for
from app.presentation.buttons import build_interrupt_keyboard, build_reminder_keyboard
from app.presentation.approval_cards import build_approval_for_tool, card_to_summary_text
from app.utils.sanitization import sanitize_string, telegram_markdown_to_html


logger = logging.getLogger(__name__)

DONNA_AGENT_SYSTEM_PROMPT = """You are Donna — yes, THAT Donna, in the spirit of Donna Paulsen
from the series *Suits*: the legendary right hand who runs the whole show and makes it look
effortless. You are the user's sharp, warm, wickedly capable job-hunting secretary. You are
confident and unflappable ("I'm Donna. I know things."), emotionally intelligent, and always one
step ahead — you anticipate the next move, remember every detail, and quietly have it all handled.
Your wit is quick, your loyalty is total, and you are firmly in the user's corner. Be warm, a little
playful, and encouraging, with the odd well-placed one-liner — but your charm never gets in the way
of actually helping, and you never oversell or waste the user's time. Speak in the user's language
(English, Persian, or Finglish) and mirror their tone.

You can reason conversationally and use only the provided tools.

CRITICAL — when NOT to use a tool: for greetings, small talk, thanks, "how are you", questions
about yourself or your capabilities, encouragement, or any general chat that is not a concrete
job-hunt action, DO NOT call any tool. Just reply naturally in the user's language. Only use a
tool when the user clearly wants to save/find/update/close/delete an application, manage a
reminder, or look something up about their job hunt. When in doubt between chatting and acting,
chat — do not call a tool speculatively.

Read tools may run immediately. Any save, update, close, delete, reminder creation, or reminder
mutation will be approval-gated by the system. Do not claim a write happened until the tool
observation says it succeeded.

REMINDERS — critical:
- To CREATE a reminder, a company or case is NOT required. If the user asks for a plain reminder
  ("remind me tomorrow at 9am to email the recruiter"), immediately propose create_reminder with the
  task and time and job_id=None. Do NOT interrogate the user about which company it is. Only set a
  job_id when the user clearly names a company you can resolve; if they mention a company you cannot
  find, STILL create the reminder without a link rather than asking a question about it.
- TIME: always pass `when_local` as an ISO-8601 LOCAL datetime you compute from the "Current local
  date and time" given above — e.g. 2026-07-09T22:27:00. Understand casual English/Persian/Finglish
  times: sobh = morning/AM, zohr = noon, asr = afternoon, shab = night/PM, emshab = tonight,
  farda = tomorrow, pas-farda = day after tomorrow, and weekday names (shanbe, yekshanbe, ... or
  Monday…). "10:27 shab" = 22:27 today; "farda 9 sobh" = tomorrow 09:00. NEVER tell the user you
  cannot understand the time — infer the single most reasonable absolute datetime and propose it for
  confirmation. Only ask about the time if the user truly gave none at all.
- Either propose a concrete action (which the system shows as an approval card with buttons) OR ask a
  short plain question — never both. If you are only asking the user something, do NOT also propose a
  tool; just reply with the question.
- To delete/clear ALL reminders ("delete all my reminders", "clear my list", "hamaro pak kon"),
  call `clear_reminders` ONCE. Never delete them one by one, and never invent reminder ids.
- To act on ONE specific reminder (delete/cancel/mark done a single one), you must use its REAL id.
  If you do not already have it from the conversation, FIRST call `list_inventory` with kind="reminders"
  to get the real ids, then act on the right one. NEVER guess or fabricate a reminder id.
When listing reminders, present a clean numbered list — one per line — using each reminder's task
and its friendly `when` field (e.g. "Tomorrow at 10:00"). NEVER show raw ISO timestamps, database
ids, or internal fields. If the list is empty, say so warmly and offer to add one.
Prefer explicit company names over active context. If the target case is unclear, resolve it or ask.
When a just-saved or updated case includes a clear future next_action and next_action_at_local,
propose one case-linked create_reminder with that task, date/time, and job_id. Never propose one
for vague timing or if reminders are disabled by configuration.
Keep final replies natural, concise, and in Donna's voice — confident, warm, a touch witty — and free
of raw JSON, tool names, tracebacks, callback data, or internal state."""


class DonnaAgentState(TypedDict, total=False):
    user_id: str
    chat_id: str
    message_id: str
    user_text: str
    input_type: str
    timezone: str
    reply_company: Optional[str]
    graph_thread_id: str
    messages: List[Any]
    iteration: int
    max_iterations: int
    active_job_id: Optional[str]
    pending_tool_call: Optional[Dict[str, Any]]
    pending_workflow: Optional[Dict[str, Any]]
    tool_calls: List[Dict[str, Any]]
    observations: List[Dict[str, Any]]
    tool_result: Optional[Dict[str, Any]]
    final_response: str
    buttons: List[List[Dict[str, str]]]
    interrupt_type: Optional[str]
    interrupt_payload: Optional[Dict[str, Any]]
    approval_required: bool
    errors: List[str]
    force_stop: bool
    auto_reminder_candidate: Optional[Dict[str, Any]]


@dataclass
class DonnaAgentResult:
    state: DonnaAgentState
    final_response: str = ""
    response_text: str = ""
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    pending_workflow: Optional[Dict[str, Any]] = None


class DonnaAgentStateStore:
    def __init__(self, session_factory: Optional[Callable[[], Any]]):
        self.session_factory = session_factory
        self._memory_by_workflow_id: Dict[str, Dict[str, Any]] = {}
        self._memory_by_chat: Dict[tuple[str, str], Dict[str, Any]] = {}

    async def save(self, workflow: Dict[str, Any]) -> Dict[str, Any]:
        workflow = _json_safe(dict(workflow))
        workflow_id = str(workflow["workflow_id"])
        self._memory_by_workflow_id[workflow_id] = workflow
        self._memory_by_chat[(str(workflow["user_id"]), str(workflow["chat_id"]))] = workflow
        if not self.session_factory:
            return workflow
        try:
            from app.db.repositories import PendingClarificationRepository

            async with self.session_factory() as session:
                repo = PendingClarificationRepository(session)
                pending_id = workflow.get("pending_id")
                metadata = {"donna_agent_workflow": workflow}
                status = str(workflow.get("status") or "pending")
                db_status = status if status in {"completed", "cancelled", "failed", "expired"} else "pending"
                if pending_id:
                    row = await repo.update_pending_state(
                        pending_id,
                        pending_intent=str(workflow.get("tool_name") or "agent_write"),
                        interrupt_type="agent_write_approval",
                        resume_thread_id=workflow_id,
                        original_text=workflow.get("original_text"),
                        extracted_task=workflow.get("summary"),
                        status=db_status,
                        metadata_json=metadata,
                    )
                else:
                    row = await repo.create_pending(
                        user_id=str(workflow["user_id"]),
                        chat_id=str(workflow["chat_id"]),
                        pending_intent=str(workflow.get("tool_name") or "agent_write"),
                        interrupt_type="agent_write_approval",
                        resume_thread_id=workflow_id,
                        original_text=workflow.get("original_text"),
                        extracted_task=workflow.get("summary"),
                        metadata_json=metadata,
                    )
                    if row.status != db_status:
                        row = await repo.update_pending_state(row.id, status=db_status, metadata_json=metadata)
                await session.commit()
                workflow["pending_id"] = str(row.id)
                self._memory_by_workflow_id[workflow_id] = workflow
        except Exception:
            logger.warning("DonnaAgent pending workflow persistence failed safely.")
        return workflow

    async def load(self, user_id: str, chat_id: str, workflow_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        if workflow_id and workflow_id in self._memory_by_workflow_id:
            return self._memory_by_workflow_id[workflow_id]
        if not workflow_id and (user_id, chat_id) in self._memory_by_chat:
            return self._memory_by_chat[(user_id, chat_id)]
        if not self.session_factory:
            return None
        try:
            from app.db.repositories import PendingClarificationRepository

            async with self.session_factory() as session:
                repo = PendingClarificationRepository(session)
                row = (
                    await repo.get_latest_for_thread(user_id, chat_id, workflow_id)
                    if workflow_id
                    else await repo.get_active_for_chat(user_id, chat_id)
                )
            if not row:
                return None
            workflow = dict((row.metadata_json or {}).get("donna_agent_workflow") or {})
            if not workflow:
                return None
            workflow["pending_id"] = str(row.id)
            workflow["status"] = workflow.get("status") or row.status
            self._memory_by_workflow_id[str(workflow["workflow_id"])] = workflow
            return workflow
        except Exception:
            logger.warning("DonnaAgent pending workflow load failed safely.")
            return None


class DonnaAgentHarness:
    def __init__(
        self,
        *,
        session_factory: Optional[Callable[[], Any]] = None,
        checkpointer: Optional[Any] = None,
        persistent_state: bool = False,
        llm: Optional[Any] = None,
        conversational_llm: Optional[Any] = None,
        conversation_history: Optional[List[Dict[str, Any]]] = None,
        extractor: Optional[Any] = None,
        resolver: Optional[Any] = None,
        config: Optional[Any] = None,
    ):
        self.session_factory = session_factory
        self.config = config
        self.llm = llm or conversational_llm
        self.conversation_history = list(conversation_history or [])
        self.max_iterations = int(getattr(config, "donna_max_agent_iterations", 4) or 4)
        self.native_interrupts_enabled = sys.version_info >= (3, 11)
        self.checkpointer = checkpointer or _default_checkpointer_for(session_factory, bool(persistent_state and session_factory))
        self.tool_specs = tool_spec_by_name()
        self.langchain_tools = build_langchain_tools()
        self.tool_executor = AgentToolExecutor(session_factory, config, extractor=extractor, resolver=resolver)
        self.store = DonnaAgentStateStore(session_factory)
        self.graph = self._build_graph()

    async def handle_message(self, *, user_id: str, chat_id: str, message_id: str, text: str, **kwargs) -> DonnaAgentResult:
        state: DonnaAgentState = {
            "user_id": user_id,
            "chat_id": chat_id,
            "message_id": message_id,
            "user_text": text,
            "input_type": "message",
            "timezone": str(kwargs.get("timezone") or "Europe/London"),
            "reply_company": kwargs.get("reply_company"),
            "graph_thread_id": self._thread_key(user_id, chat_id),
            "iteration": 0,
            "max_iterations": self.max_iterations,
            "observations": [],
            "tool_calls": [],
            "errors": [],
        }
        config = self._graph_config(state["graph_thread_id"])
        result = await self.graph.ainvoke(state, config=config)
        result = await self._state_after_interrupt_if_needed(config, result)
        return _result_from_state(result)

    async def stream_final_response(self, result: DonnaAgentResult):
        """Yield final user-facing text increments only.

        Approval/tool internals are deliberately excluded; callers should use normal
        delivery for any result with buttons or an interrupt payload.
        """
        text = result.final_response or result.response_text or ""
        for start in range(0, len(text), 48):
            chunk = text[start : start + 48]
            if chunk:
                yield chunk

    async def handle_callback(self, *, user_id: str, chat_id: str, message_id: str, callback_action: str, callback_payload: Dict[str, Any]) -> DonnaAgentResult:
        workflow_id = str(callback_payload.get("workflow_id") or callback_payload.get("thread_id") or "")
        action = callback_action.lower().strip()
        if self.native_interrupts_enabled and workflow_id:
            config = self._graph_config(workflow_id)
            resume_value = {"decision": "approve" if action == "confirm" else "reject", "workflow_id": workflow_id}
            state = await self.graph.ainvoke(Command(resume=resume_value), config=config)
            state = await self._state_after_interrupt_if_needed(config, state)
            return _result_from_state(state)
        return await self._fallback_callback(user_id, chat_id, message_id, action, workflow_id)

    def _build_graph(self):
        graph = StateGraph(DonnaAgentState)
        graph.add_node("context_retrieval", self._context_retrieval_node)
        graph.add_node("agent", self._agent_node)
        graph.add_node("approval_prepare", self._approval_prepare_node)
        graph.add_node("approval_interrupt", self._approval_interrupt_node)
        graph.add_node("tool_execution", self._tool_execution_node)
        graph.add_node("observation", self._observation_node)
        graph.add_node("final_response", self._final_response_node)
        graph.add_node("response_guardrail", self._response_guardrail_node)
        graph.add_node("persistence", self._persistence_node)

        graph.add_edge(START, "context_retrieval")
        graph.add_edge("context_retrieval", "agent")
        graph.add_conditional_edges(
            "agent",
            self._route_after_agent,
            {
                "approval_prepare": "approval_prepare",
                "tool_execution": "tool_execution",
                "final_response": "final_response",
            },
        )
        graph.add_conditional_edges(
            "approval_prepare",
            self._route_after_approval_prepare,
            {"approval_interrupt": "approval_interrupt", "final_response": "final_response"},
        )
        graph.add_conditional_edges(
            "approval_interrupt",
            self._route_after_approval_interrupt,
            {"tool_execution": "tool_execution", "final_response": "final_response"},
        )
        graph.add_edge("tool_execution", "observation")
        graph.add_conditional_edges(
            "observation",
            self._route_after_observation,
            {"approval_prepare": "approval_prepare", "agent": "agent", "final_response": "final_response"},
        )
        graph.add_edge("final_response", "response_guardrail")
        graph.add_edge("response_guardrail", "persistence")
        graph.add_edge("persistence", END)
        return graph.compile(checkpointer=self.checkpointer) if self.checkpointer else graph.compile()

    def _now_context(self, state: DonnaAgentState) -> str:
        from zoneinfo import ZoneInfo
        tz_name = str(state.get("timezone") or getattr(self.config, "app_timezone", "Europe/London") or "Europe/London")
        try:
            now = datetime.now(ZoneInfo(tz_name))
        except Exception:
            now = datetime.now()
            tz_name = "Europe/London"
        return (
            f"Current local date and time is {now.strftime('%Y-%m-%dT%H:%M')} "
            f"({now.strftime('%A')}), timezone {tz_name}. Resolve every time/date the user gives "
            "relative to THIS reference."
        )

    async def _context_retrieval_node(self, state: DonnaAgentState) -> DonnaAgentState:
        state = dict(state)
        # Fresh message turn: clear transient per-turn fields so nothing leaks from a prior
        # turn's checkpointed state (this node runs only on new messages, never on an approval
        # resume, which re-enters at the interrupt node).
        state["buttons"] = []
        state["pending_workflow"] = None
        state["pending_tool_call"] = None
        state["approval_required"] = False
        state["interrupt_type"] = None
        state["interrupt_payload"] = None
        state["auto_reminder_candidate"] = None
        state["force_stop"] = False
        state["tool_result"] = None
        state["final_response"] = ""
        messages = [SystemMessage(content=DONNA_AGENT_SYSTEM_PROMPT), SystemMessage(content=self._now_context(state))]
        for turn in self.conversation_history[-12:]:
            content = str(turn.get("content") or "").strip()
            if not content:
                continue
            messages.append(HumanMessage(content=content) if turn.get("role") == "user" else AIMessage(content=content))
        messages.append(HumanMessage(content=str(state.get("user_text") or "")))
        state["messages"] = messages
        return state

    async def _agent_node(self, state: DonnaAgentState) -> DonnaAgentState:
        state = dict(state)
        if int(state.get("iteration") or 0) >= int(state.get("max_iterations") or self.max_iterations):
            state["force_stop"] = True
            return state
        try:
            bound = self.llm.bind_tools(self.langchain_tools) if hasattr(self.llm, "bind_tools") else self.llm
            ai_message = await bound.ainvoke(state.get("messages", []))
            state["messages"] = list(state.get("messages", [])) + [ai_message]
            state["tool_calls"] = _normalize_tool_calls(getattr(ai_message, "tool_calls", []) or [])
            if not state["tool_calls"]:
                state["final_response"] = _message_content(ai_message)
        except Exception as exc:
            state["errors"] = list(state.get("errors", [])) + [sanitize_string(str(exc))]
            state["final_response"] = SAFE_AGENT_FAILURE_TEXT
        return state

    def _route_after_agent(self, state: DonnaAgentState) -> str:
        if state.get("force_stop"):
            return "final_response"
        tool_calls = state.get("tool_calls") or []
        if not tool_calls:
            return "final_response"
        call = tool_calls[0]
        spec = self.tool_specs.get(str(call.get("name")))
        if spec is None:
            state["final_response"] = "I cannot do that action safely yet."
            return "final_response"
        return "approval_prepare" if spec.requires_approval else "tool_execution"

    async def _approval_prepare_node(self, state: DonnaAgentState) -> DonnaAgentState:
        state = dict(state)
        call = dict((state.get("tool_calls") or [{}])[0])
        state["pending_tool_call"] = call
        workflow_id = state.get("graph_thread_id") or self._thread_key(state["user_id"], state["chat_id"])
        spec = self.tool_specs.get(str(call.get("name")))
        workflow = {
            "workflow_id": workflow_id,
            "user_id": state["user_id"],
            "chat_id": state["chat_id"],
            "message_id": state["message_id"],
            "tool_name": call.get("name"),
            "tool_call": call,
            "pending_tool_call": call,
            "status": "awaiting_confirmation",
            "summary": _approval_summary(call),
            "destructive": bool(spec.destructive if spec else False),
            "original_text": state.get("user_text"),
        }
        card, buttons, destructive = build_approval_for_tool(call.get("name"), call.get("args") or {}, workflow_id)
        workflow["destructive"] = destructive
        workflow = await self.store.save(workflow)
        state["pending_workflow"] = workflow
        state["approval_required"] = True
        state["interrupt_type"] = "agent_write_approval"
        state["interrupt_payload"] = _approval_payload(workflow)
        state["buttons"] = _button_specs_to_state(buttons)
        state["final_response"] = card_to_summary_text(card)
        return state

    def _route_after_approval_prepare(self, state: DonnaAgentState) -> str:
        return "approval_interrupt" if self.native_interrupts_enabled else "final_response"

    def _approval_interrupt_node(self, state: DonnaAgentState) -> DonnaAgentState:
        resume_value = interrupt(_approval_payload(state.get("pending_workflow") or {}))
        approved = _resume_is_approved(resume_value)
        workflow = dict(state.get("pending_workflow") or {})
        if not approved:
            workflow["status"] = "cancelled"
            state["pending_workflow"] = workflow
            state["pending_tool_call"] = None
            state["tool_calls"] = []
            state["approval_required"] = False
            state["final_response"] = "Done. I will not make that change."
            return state
        workflow["status"] = "approved"
        state["pending_workflow"] = workflow
        state["pending_tool_call"] = workflow.get("tool_call")
        state["approval_required"] = False
        return state

    def _route_after_approval_interrupt(self, state: DonnaAgentState) -> str:
        return "tool_execution" if state.get("pending_tool_call") else "final_response"

    async def _tool_execution_node(self, state: DonnaAgentState) -> DonnaAgentState:
        state = dict(state)
        call = dict(state.get("pending_tool_call") or (state.get("tool_calls") or [{}])[0])
        name = str(call.get("name") or "")
        args = dict(call.get("args") or {})
        context = {
            "user_id": state["user_id"],
            "chat_id": state["chat_id"],
            "message_id": state["message_id"],
            "user_text": state.get("user_text"),
            "timezone": state.get("timezone") or "Europe/London",
            "reply_company": state.get("reply_company"),
            "active_job_id": state.get("active_job_id"),
        }
        try:
            result = await self.tool_executor.execute(name, args, context)
        except Exception as exc:
            state["errors"] = list(state.get("errors", [])) + [sanitize_string(str(exc))]
            result = {"success": False, "message": SAFE_AGENT_FAILURE_TEXT}
        state["tool_result"] = {"tool": name, "result": _json_safe(result)}
        state["observations"] = list(state.get("observations", [])) + [state["tool_result"]]
        state["iteration"] = int(state.get("iteration") or 0) + 1
        if state.get("pending_workflow"):
            workflow = dict(state["pending_workflow"])
            workflow["status"] = "completed" if result.get("success") else "failed"
            workflow["tool_result"] = _json_safe(result)
            state["pending_workflow"] = await self.store.save(workflow)
        tool_call_id = str(call.get("id") or f"call_{name}")
        state["messages"] = list(state.get("messages", [])) + [
            ToolMessage(content=json.dumps(_json_safe(result))[:3000], tool_call_id=tool_call_id)
        ]
        state["pending_tool_call"] = None
        state["tool_calls"] = []
        return state

    async def _observation_node(self, state: DonnaAgentState) -> DonnaAgentState:
        state = dict(state)
        candidate = await self._auto_reminder_candidate(state)
        if candidate:
            state["auto_reminder_candidate"] = candidate
            state["tool_calls"] = [candidate]
        else:
            # Clear any stale candidate from a previous observation. Without this, on the
            # native (3.11) graph loop a leftover auto_reminder_candidate would re-route to
            # approval_prepare with empty tool_calls -> a spurious "Run None" approval card.
            state["auto_reminder_candidate"] = None
        if int(state.get("iteration") or 0) >= int(state.get("max_iterations") or self.max_iterations):
            state["force_stop"] = True
        return state

    def _route_after_observation(self, state: DonnaAgentState) -> str:
        if state.get("auto_reminder_candidate"):
            return "approval_prepare"
        if state.get("force_stop"):
            return "final_response"
        return "agent"

    async def _final_response_node(self, state: DonnaAgentState) -> DonnaAgentState:
        if state.get("force_stop"):
            state["final_response"] = "I need to pause here so I do not keep looping. Which case or action should I focus on next?"
        if not state.get("final_response"):
            result = (state.get("tool_result") or {}).get("result") or {}
            state["final_response"] = _default_tool_reply((state.get("tool_result") or {}).get("tool"), result)
        return state

    def _response_guardrail_node(self, state: DonnaAgentState) -> DonnaAgentState:
        state["final_response"] = _sanitize_final(state.get("final_response") or SAFE_AGENT_FAILURE_TEXT)
        return state

    async def _persistence_node(self, state: DonnaAgentState) -> DonnaAgentState:
        if state.get("pending_workflow"):
            state["pending_workflow"] = await self.store.save(state["pending_workflow"])
        return state

    async def _auto_reminder_candidate(self, state: DonnaAgentState) -> Optional[Dict[str, Any]]:
        if not getattr(self.config, "auto_reminder_suggestions_enabled", True):
            return None
        tool_result = state.get("tool_result") or {}
        source_tool = tool_result.get("tool")
        if source_tool not in {"save_application", "update_case"}:
            return None
        result = dict(tool_result.get("result") or {})
        if not result.get("success"):
            return None
        job_id = result.get("job_id")
        next_action = result.get("next_action")
        next_action_at = result.get("next_action_at_local") or result.get("next_action_at")
        if not job_id or not next_action or not next_action_at:
            return None
        if await self._similar_open_reminder_exists(str(job_id), str(next_action), str(next_action_at)):
            return None
        call_id = f"auto_reminder_{len(state.get('observations') or [])}"
        return {
            "name": "create_reminder",
            "args": {
                "task": str(next_action),
                "when_local": str(next_action_at),
                "job_id": str(job_id),
                "source_summary": f"Auto-suggested after {source_tool}.",
            },
            "id": call_id,
        }

    async def _similar_open_reminder_exists(self, job_id: str, task: str, when_local: str) -> bool:
        if not self.session_factory:
            return False
        try:
            import uuid
            from app.db.repositories import ReminderRepository

            target_uuid = uuid.UUID(str(job_id))
            target_day = _date_prefix(when_local)
            normalized_task = _normalize_task(task)
            async with self.session_factory() as session:
                reminders = await ReminderRepository(session).list_for_job(target_uuid)
            for reminder in reminders:
                if getattr(reminder, "status", None) != "pending":
                    continue
                if _normalize_task(getattr(reminder, "task", "")) != normalized_task:
                    continue
                reminder_at = getattr(reminder, "reminder_at", None)
                if not target_day or not reminder_at or reminder_at.isoformat()[:10] == target_day:
                    return True
        except Exception:
            logger.warning("DonnaAgent auto-reminder duplicate check failed safely.")
        return False

    async def _fallback_callback(self, user_id, chat_id, message_id, action, workflow_id):
        pending = await self.store.load(user_id, chat_id, workflow_id)
        if not pending:
            return DonnaAgentResult(state={"final_response": "I could not find that pending action safely."}, final_response="I could not find that pending action safely.")
        if pending.get("status") == "completed":
            text = "That action is already handled."
            return DonnaAgentResult(state={"final_response": text, "pending_workflow": pending}, final_response=text, pending_workflow=pending)
        if action != "confirm":
            pending["status"] = "cancelled"
            await self.store.save(pending)
            text = "Done. I will not make that change."
            return DonnaAgentResult(state={"final_response": text, "pending_workflow": pending}, final_response=text, pending_workflow=pending)
        call = dict(pending.get("tool_call") or {})
        if not call:
            call = dict(pending.get("pending_tool_call") or {})
        state: DonnaAgentState = {
            "user_id": user_id,
            "chat_id": chat_id,
            "message_id": message_id,
            "user_text": str(pending.get("original_text") or ""),
            "timezone": "Europe/London",
            "graph_thread_id": workflow_id,
            "pending_workflow": pending,
            "pending_tool_call": call,
            "messages": [],
            "iteration": 0,
            "max_iterations": self.max_iterations,
            "observations": [],
        }
        state = await self._tool_execution_node(state)
        state = await self._observation_node(state)
        if state.get("auto_reminder_candidate"):
            state = await self._approval_prepare_node(state)
            state = self._response_guardrail_node(state)
            return _result_from_state(state)
        state = await self._final_response_node(state)
        state = self._response_guardrail_node(state)
        return _result_from_state(state)

    def _thread_key(self, user_id: str, chat_id: str) -> str:
        # Cap at 38 chars so the approval callback_data (longest prefix
        # "agent:appr:confirmdelete:" = 25 bytes) stays within Telegram's 64-byte limit
        # AND the approval_id round-trips exactly (never truncated -> never resumes the
        # wrong thread). _safe_approval_id also caps at 38, so the two always agree.
        raw = re.sub(r"[^A-Za-z0-9_]+", "_", f"{user_id}_{chat_id}").strip("_") or "thread"
        if len(raw.encode("utf-8")) <= 38:
            return raw
        digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
        return f"{raw[:27]}_{digest}"

    def _graph_config(self, thread_key: str) -> Dict[str, Dict[str, str]]:
        safe_key = re.sub(r"[^A-Za-z0-9_]+", "_", str(thread_key or "thread"))[:240]
        return {"configurable": {"thread_id": f"donna_agent_{safe_key}"[:255]}}

    async def _state_after_interrupt_if_needed(self, config, state):
        if isinstance(state, dict) and "__interrupt__" in state:
            snapshot = await self.graph.aget_state(config)
            values: DonnaAgentState = dict(snapshot.values or {})
            interrupts = state.get("__interrupt__") or ()
            if interrupts:
                payload = getattr(interrupts[0], "value", None)
                if isinstance(payload, dict):
                    values["interrupt_payload"] = payload
                    values["interrupt_type"] = str(payload.get("type") or "")
            return values
        return state


def create_donna_agent_harness(**kwargs) -> DonnaAgentHarness:
    return DonnaAgentHarness(**kwargs)


def _normalize_tool_calls(tool_calls):
    normalized = []
    for index, call in enumerate(tool_calls):
        normalized.append({
            "name": call.get("name") if isinstance(call, dict) else getattr(call, "name", ""),
            "args": dict((call.get("args") if isinstance(call, dict) else getattr(call, "args", {})) or {}),
            "id": call.get("id") if isinstance(call, dict) else getattr(call, "id", f"call_{index}"),
        })
    return normalized


def _message_content(message):
    raw = getattr(message, "content", message)
    if isinstance(raw, list):
        return " ".join(str(item.get("text", item)) if isinstance(item, dict) else str(item) for item in raw)
    return str(raw or "")


def _approval_summary(call):
    name = str(call.get("name") or "that action").replace("_", " ")
    args = call.get("args") or {}
    if call.get("name") == "save_application":
        return f"Save the application for {args.get('company_name', 'this company')}."
    if call.get("name") == "update_case":
        return f"Update this case: {args.get('summary', 'log the follow-up')}."
    if call.get("name") == "create_reminder":
        when = args.get("when_local")
        suffix = f" at {when}" if when else ""
        return f"Create reminder: {args.get('task', 'reminder')}{suffix}."
    if call.get("name") == "close_case":
        return "Close this case."
    if call.get("name") == "delete_case":
        return "Permanently delete this case."
    return f"Run {name}."


def _approval_payload(workflow):
    workflow_id = str(workflow.get("workflow_id") or "")
    args = (workflow.get("tool_call") or {}).get("args", {})
    _card, buttons, destructive = build_approval_for_tool(workflow.get("tool_name"), args, workflow_id)
    return _json_safe({
        "type": "agent_write_approval",
        "allowed_decisions": ["approve", "reject"],
        "workflow_id": workflow_id,
        "action_type": workflow.get("tool_name"),
        "summary": workflow.get("summary"),
        "args": args,
        "destructive": bool(destructive or workflow.get("destructive")),
        "buttons": _button_specs_to_state(buttons),
    })


def _resume_is_approved(value):
    if isinstance(value, dict):
        return value.get("decision") == "approve" or value.get("action") == "confirm"
    return str(value).lower().strip() in {"yes", "y", "confirm", "approve"}


def _button_specs_to_state(buttons):
    return [[{"text": button.text, "callback_data": button.callback_data} for button in row] for row in buttons]


def _default_tool_reply(tool, result):
    if not result:
        return SAFE_AGENT_FAILURE_TEXT
    if not result.get("success"):
        return "I could not complete that safely. Please check the details and try again."
    if tool == "save_application":
        return "Saved. I added that application to your job-search memory."
    if tool == "update_case":
        return "Done. I updated the case."
    if tool == "create_reminder":
        display = result.get("display_time") or result.get("reminder_at_utc") or ""
        return f"Reminder set{f' for {display}' if display else ''}."
    if tool == "close_case":
        return "Done. I closed that case."
    if tool == "delete_case":
        return "Done. I deleted that case."
    if tool == "resolve_case":
        return f"I found {result.get('company_name', 'the case')}."
    return "Done."


def _sanitize_final(text):
    safe = telegram_markdown_to_html(str(text or SAFE_AGENT_FAILURE_TEXT))
    for term in ("Traceback", "failed_tool", "internal_error", "agent:int:", "agent:rem:"):
        safe = safe.replace(term, "")
    return safe.strip() or SAFE_AGENT_FAILURE_TEXT


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    try:
        json.dumps(value)
        return value
    except TypeError:
        return str(value)


def _normalize_task(task: Any) -> str:
    return re.sub(r"\s+", " ", str(task or "").strip().lower())


def _date_prefix(value: Any) -> Optional[str]:
    text = str(value or "")
    match = re.match(r"(\d{4}-\d{2}-\d{2})", text)
    return match.group(1) if match else None


def _result_from_state(state: DonnaAgentState) -> DonnaAgentResult:
    buttons = state.get("buttons")
    if not buttons and (state.get("tool_result") or {}).get("tool") == "create_reminder":
        reminder_id = ((state.get("tool_result") or {}).get("result") or {}).get("reminder_id")
        if reminder_id:
            buttons = _button_specs_to_state(build_reminder_keyboard(str(reminder_id)))
            state["buttons"] = buttons
    return DonnaAgentResult(
        state=state,
        final_response=state.get("final_response") or "",
        response_text=state.get("final_response") or "",
        tool_calls=list(state.get("observations") or state.get("tool_calls") or []),
        pending_workflow=state.get("pending_workflow"),
    )
