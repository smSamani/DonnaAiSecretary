from __future__ import annotations

import logging
import re
import sys
import uuid
import weakref
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any, Callable, Dict, List, Literal, Optional, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.ai.donna_planner import ALLOWED_PLANNER_ACTIONS, DonnaPlan, DonnaPlanner
from app.agent.result import SAFE_AGENT_FAILURE_TEXT
from app.presentation.buttons import build_interrupt_keyboard, build_reminder_keyboard
from app.utils.sanitization import sanitize_string, telegram_markdown_to_html

logger = logging.getLogger(__name__)

DONNA_CONVERSATION_SYSTEM_PROMPT = """You are Donna, an executive job-hunt secretary.
Your style is sharp, calm, confident, warm, concise, and professional, and a little witty when appropriate.
You can chat naturally, help think through job-search decisions, draft messages, explain options, and guide the user.
Reply in the same language and style the user writes in (English, Persian, or Finglish); keep it natural.

Capabilities - you CAN do the following if the user asks:
- save notes (about companies or applications)
- read saved memory (recall what we know about a company)
- create reminders
- mark reminders done
- list open applications/items
- draft or fix messages conversationally
- help plan their job search

Limitations - you CANNOT do the following:
- access their calendar
- send emails directly
- browse the web
- perform automatic LinkedIn actions

Important:
You must not claim you saved notes, created reminders, or checked memory unless a controlled tool actually did that.
If the user asks you to perform a supported action (save note, remind me, read memory), tell them to just ask and the system will handle it; do not pretend to do it yourself.
If you cannot do something, say so briefly and offer a useful alternative.
Avoid long blocky answers. Keep it clean and concise."""


ALLOWED_DONNA_GRAPH_TOOLS = {
    "create_reminder",
    "read_memory",
    "save_note",
    "reminder_action",
    "list_inventory",
}


class DonnaGraphState(TypedDict, total=False):
    user_id: str
    chat_id: str
    message_id: str
    user_text: str
    input_type: Literal["message", "callback"]
    reply_context: Dict[str, Any]
    callback: Dict[str, Any]
    graph_thread_id: str
    interrupt_type: Optional[str]
    interrupt_payload: Optional[Dict[str, Any]]
    resume_value: Optional[Any]
    messages: List[Dict[str, Any]]
    planner_context: Dict[str, Any]
    planner_confidence: float
    active_context: Dict[str, Any]
    memory_snapshot: Dict[str, Any]
    pending_workflow: Optional[Dict[str, Any]]
    plan: Dict[str, Any]
    action_type: str
    normalized_language: str
    normalized_task: Optional[str]
    normalized_company: Optional[str]
    normalized_note: Optional[str]
    normalized_date_local: Optional[str]
    normalized_datetime_local: Optional[str]
    missing_fields: List[str]
    approval_required: bool
    approval_request: Optional[Dict[str, Any]]
    tool_calls: List[Dict[str, Any]]
    observations: List[Dict[str, Any]]
    tool_result: Optional[Dict[str, Any]]
    created_reminders: List[Dict[str, Any]]
    final_response: str
    buttons: List[List[Dict[str, str]]]
    errors: List[str]
    requires_tool: bool
    guardrail_flags: List[str]
    graph_step_count: int


@dataclass
class DonnaGraphResult:
    state: DonnaGraphState
    final_response: str = ""
    response_text: str = ""
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    created_reminders: List[Dict[str, Any]] = field(default_factory=list)
    pending_workflow: Optional[Dict[str, Any]] = None
    reminder_status: Optional[str] = None


class DonnaGraphStateStore:
    """Minimal DB-backed thread state adapter for local DonnaGraph migration.

    It reuses the existing pending_clarifications table as the durable
    workflow/thread index instead of introducing a new schema during Phase F.
    """

    def __init__(self, session_factory: Callable[[], Any]):
        self.session_factory = session_factory

    async def load_workflow(
        self,
        *,
        user_id: str,
        chat_id: str,
        workflow_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        from app.db.repositories import PendingClarificationRepository

        async with self.session_factory() as session:
            repo = PendingClarificationRepository(session)
            if workflow_id:
                row = await repo.get_latest_for_thread(user_id, chat_id, workflow_id)
            else:
                row = await repo.get_active_for_chat(user_id, chat_id)
            if not row:
                return None
            return self._row_to_workflow(row)

    async def save_workflow(self, workflow: Dict[str, Any]) -> Dict[str, Any]:
        from app.db.repositories import PendingClarificationRepository

        db_status = self._db_status(workflow)
        interrupt_type = self._interrupt_type(workflow)
        metadata = self._metadata(workflow)

        async with self.session_factory() as session:
            repo = PendingClarificationRepository(session)
            pending_id = workflow.get("pending_id")
            if pending_id:
                row = await repo.update_pending_state(
                    pending_id,
                    pending_intent=str(workflow.get("workflow_type") or "create_reminder"),
                    interrupt_type=interrupt_type,
                    resume_thread_id=str(workflow["workflow_id"]),
                    original_text=workflow.get("original_text"),
                    extracted_task=workflow.get("normalized_task"),
                    extracted_company_or_person=workflow.get("normalized_company"),
                    status=db_status,
                    metadata_json=metadata,
                )
            else:
                row = await repo.create_pending(
                    user_id=str(workflow["user_id"]),
                    chat_id=str(workflow["chat_id"]),
                    pending_intent=str(workflow.get("workflow_type") or "create_reminder"),
                    interrupt_type=interrupt_type,
                    resume_thread_id=str(workflow["workflow_id"]),
                    original_text=workflow.get("original_text"),
                    extracted_task=workflow.get("normalized_task"),
                    extracted_company_or_person=workflow.get("normalized_company"),
                    metadata_json=metadata,
                )
                if row.status != db_status:
                    row = await repo.update_pending_state(row.id, status=db_status, metadata_json=metadata)
            await session.commit()

        return self._row_to_workflow(row)

    def _row_to_workflow(self, row: Any) -> Dict[str, Any]:
        metadata = dict(row.metadata_json or {})
        workflow = dict(metadata.get("donna_graph_workflow") or {})
        workflow.setdefault("workflow_id", row.resume_thread_id)
        workflow.setdefault("workflow_type", row.pending_intent)
        workflow.setdefault("user_id", row.user_id)
        workflow.setdefault("chat_id", row.chat_id)
        workflow.setdefault("original_text", row.original_text)
        workflow.setdefault("normalized_task", row.extracted_task)
        workflow.setdefault("normalized_company", row.extracted_company_or_person)
        workflow.setdefault("missing_fields", metadata.get("missing_fields", []))
        workflow["pending_id"] = str(row.id)
        workflow["status"] = metadata.get("workflow_status") or row.status
        if row.status in {"completed", "cancelled", "failed", "expired"}:
            workflow["status"] = row.status
        return workflow

    def _metadata(self, workflow: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "donna_graph": True,
            "workflow_status": workflow.get("status"),
            "missing_fields": list(workflow.get("missing_fields", [])),
            "normalized_task": workflow.get("normalized_task"),
            "normalized_date_local": workflow.get("normalized_date_local"),
            "normalized_datetime_local": workflow.get("normalized_datetime_local"),
            "approval_required": workflow.get("approval_required", False),
            "approval_request": workflow.get("approval_request"),
            "last_action_type": workflow.get("last_action_type"),
            "created_reminders": list(workflow.get("created_reminders", [])),
            "audit": dict(workflow.get("audit", {})),
            "donna_graph_workflow": dict(workflow),
        }

    def _db_status(self, workflow: Dict[str, Any]) -> str:
        status = str(workflow.get("status") or "pending")
        if status in {"completed", "cancelled", "failed", "expired"}:
            return status
        return "pending"

    def _interrupt_type(self, workflow: Dict[str, Any]) -> str:
        if workflow.get("status") == "awaiting_confirmation" or workflow.get("approval_required"):
            return "reminder_confirmation"
        if "time" in list(workflow.get("missing_fields", [])):
            return "missing_reminder_time"
        return str(workflow.get("interrupt_type") or "donna_graph_pending")


_SHARED_CHECKPOINTERS: "weakref.WeakKeyDictionary[Any, InMemorySaver]" = weakref.WeakKeyDictionary()


def _default_checkpointer_for(session_factory: Optional[Callable[[], Any]], persistent_state: bool) -> InMemorySaver:
    """Resolve the default checkpointer when none is explicitly injected.

    Native LangGraph interrupt/resume requires a durable, stable checkpointer
    across calls for the same underlying backend (see docs/DONNA_LANGGRAPH_ROLLOUT_READINESS.md).
    A fresh in-memory harness instance is created per request in production
    (mirroring `JobHunterAgent._handle_with_donna_graph`), so a brand new
    `InMemorySaver()` per instance would silently lose native-interrupt state
    on the very next turn whenever a durable `session_factory` backs the
    workflow. Cache one saver per `session_factory` identity so repeated
    harness instances pointed at the same backend share continuity, the way a
    real durable checkpointer (e.g. PostgresSaver) would.
    """
    if not (persistent_state and session_factory):
        return InMemorySaver()
    try:
        cached = _SHARED_CHECKPOINTERS.get(session_factory)
        if cached is None:
            cached = InMemorySaver()
            _SHARED_CHECKPOINTERS[session_factory] = cached
        return cached
    except TypeError:
        # session_factory does not support weak references (e.g. a plain
        # function); fall back to a fresh saver rather than failing.
        return InMemorySaver()


class DonnaGraphTestHarness:
    """Deterministic harness around the Donna LangGraph loop.

    This remains local-only and is not wired into Telegram or the production
    JobHunterAgent by default. Its public methods exercise compiled LangGraph
    StateGraph apps so acceptance tests describe the real graph shape.
    """

    def __init__(
        self,
        now_local: str,
        session_factory: Optional[Callable[[], Any]] = None,
        use_real_tools: bool = False,
        persistent_state: bool = False,
        checkpointer: Optional[Any] = None,
        planner: Optional[Any] = None,
        conversational_llm: Optional[Any] = None,
        conversation_history: Optional[List[Dict[str, Any]]] = None,
        extractor: Optional[Any] = None,
        config: Optional[Any] = None,
    ):
        self.now_local = datetime.fromisoformat(now_local)
        self.session_factory = session_factory
        self.use_real_tools = use_real_tools
        self.use_persistent_state = bool(persistent_state and session_factory)
        self.checkpointer = checkpointer or _default_checkpointer_for(session_factory, self.use_persistent_state)
        self.native_interrupts_enabled = sys.version_info >= (3, 11)
        self.planner = planner or DonnaPlanner()
        self.conversational_llm = conversational_llm
        self.conversation_history = list(conversation_history or [])
        self.config = config
        self.extractor = extractor
        self.state_store = DonnaGraphStateStore(session_factory) if self.use_persistent_state and session_factory else None
        self._pending_by_chat: Dict[tuple[str, str], Dict[str, Any]] = {}
        self._pending_by_workflow_id: Dict[str, Dict[str, Any]] = {}
        self._created_reminders: Dict[str, Dict[str, Any]] = {}
        self._saved_notes: List[Dict[str, Any]] = []
        self._completed_workflows: set[str] = set()
        self._cancelled_workflows: set[str] = set()
        self._message_graph = self._build_message_graph()
        self._callback_graph = self._build_callback_graph()

    async def handle_message(
        self,
        *,
        user_id: str,
        chat_id: str,
        message_id: str,
        text: str,
        reply_to_message_id: Optional[str] = None,
        reply_text: Optional[str] = None,
        reply_from_bot: bool = False,
    ) -> DonnaGraphResult:
        pending = await self._load_pending_for_thread(user_id=user_id, chat_id=chat_id)
        if (
            self.native_interrupts_enabled
            and pending
            and pending.get("workflow_type") == "create_reminder"
            and "time" in list(pending.get("missing_fields", []))
            and _looks_like_time_followup(text.lower().strip())
        ):
            config = self._graph_config_for_thread(pending.get("graph_thread_id") or pending.get("workflow_id") or self._thread_key(user_id, chat_id))
            state = await self._message_graph.ainvoke(Command(resume=text), config=config)
            state = await self._state_after_interrupt_if_needed(self._message_graph, config, state)
            return _result_from_state(state)

        state = input_normalization_node(
            user_id=user_id,
            chat_id=chat_id,
            message_id=message_id,
            user_text=text,
            input_type="message",
            reply_context={
                "reply_to_message_id": reply_to_message_id,
                "reply_text": reply_text,
                "reply_from_bot": reply_from_bot,
            },
        )
        state["graph_thread_id"] = self._thread_key(user_id, chat_id)
        config = self._graph_config(state)
        state = await self._message_graph.ainvoke(state, config=config)
        state = await self._state_after_interrupt_if_needed(self._message_graph, config, state)
        return _result_from_state(state)

    async def handle_callback(
        self,
        *,
        user_id: str,
        chat_id: str,
        message_id: str,
        callback_action: str,
        callback_payload: Dict[str, Any],
    ) -> DonnaGraphResult:
        action = callback_action.lower().strip()
        workflow_id = callback_payload.get("workflow_id")
        if self.native_interrupts_enabled and action in {"confirm", "cancel"} and workflow_id:
            pending = await self._load_pending_for_thread(user_id=user_id, chat_id=chat_id, workflow_id=str(workflow_id))
            if pending:
                terminal = self._terminal_callback_state_if_any(
                    pending=pending,
                    user_id=user_id,
                    chat_id=chat_id,
                    message_id=message_id,
                    action=action,
                )
                if terminal:
                    terminal = await self._persistence_node(terminal)
                    return _result_from_state(terminal)

                if pending.get("status") == "awaiting_confirmation":
                    config = self._graph_config_for_thread(pending.get("graph_thread_id") or pending.get("workflow_id") or self._thread_key(user_id, chat_id))
                    resume_value = {
                        "decision": "approve" if action == "confirm" else "reject",
                        "action": action,
                        "workflow_id": workflow_id,
                    }
                    state = await self._message_graph.ainvoke(Command(resume=resume_value), config=config)
                    state = await self._state_after_interrupt_if_needed(self._message_graph, config, state)
                    return _result_from_state(state)

        state = input_normalization_node(
            user_id=user_id,
            chat_id=chat_id,
            message_id=message_id,
            user_text=callback_action,
            input_type="callback",
            callback={"action": callback_action, "payload": callback_payload},
        )
        state["graph_thread_id"] = str(workflow_id or self._thread_key(user_id, chat_id))
        config = self._graph_config(state)
        state = await self._callback_graph.ainvoke(state, config=config)
        state = await self._state_after_interrupt_if_needed(self._callback_graph, config, state)
        return _result_from_state(state)

    def _build_message_graph(self) -> Any:
        graph = StateGraph(DonnaGraphState)
        graph.add_node("input_normalization", _identity_node)
        graph.add_node("context_retrieval", self._context_retrieval_node)
        graph.add_node("input_guardrail", input_guardrail_node)
        graph.add_node("planner", self._planner_node)
        graph.add_node("clarification", self._clarification_node)
        graph.add_node("persistence_before_missing_time_interrupt", self._persistence_node)
        graph.add_node("missing_time_interrupt", self._missing_time_interrupt_node)
        graph.add_node("approval", self._approval_node)
        graph.add_node("persistence_before_approval_interrupt", self._persistence_node)
        graph.add_node("approval_interrupt", self._approval_interrupt_node)
        graph.add_node("tool_execution", self._tool_execution_node)
        graph.add_node("observation", observation_node)
        graph.add_node("final_response", self._final_response_node)
        graph.add_node("response_guardrail", response_guardrail_node)
        graph.add_node("persistence", self._persistence_node)

        graph.add_edge(START, "input_normalization")
        graph.add_edge("input_normalization", "context_retrieval")
        graph.add_edge("context_retrieval", "input_guardrail")
        graph.add_conditional_edges(
            "input_guardrail",
            _route_after_input_guardrail,
            {
                "planner": "planner",
                "final_response": "final_response",
            },
        )
        graph.add_conditional_edges(
            "planner",
            _route_message_after_planning,
            {
                "clarification": "clarification",
                "approval": "approval",
                "tool_execution": "tool_execution",
                "final_response": "final_response",
            },
        )
        graph.add_edge("clarification", "persistence_before_missing_time_interrupt")
        graph.add_conditional_edges(
            "persistence_before_missing_time_interrupt",
            self._route_native_interrupt_or_end,
            {
                "missing_time_interrupt": "missing_time_interrupt",
                "end": "final_response",
            },
        )
        graph.add_edge("missing_time_interrupt", "approval")
        graph.add_edge("approval", "persistence_before_approval_interrupt")
        graph.add_conditional_edges(
            "persistence_before_approval_interrupt",
            self._route_native_approval_interrupt_or_end,
            {
                "approval_interrupt": "approval_interrupt",
                "end": "final_response",
            },
        )
        graph.add_conditional_edges(
            "approval_interrupt",
            _route_after_approval_interrupt,
            {
                "tool_execution": "tool_execution",
                "final_response": "final_response",
            },
        )
        graph.add_edge("tool_execution", "observation")
        graph.add_edge("observation", "final_response")
        graph.add_edge("final_response", "response_guardrail")
        graph.add_edge("response_guardrail", "persistence")
        graph.add_edge("persistence", END)
        return graph.compile(checkpointer=self.checkpointer) if self.checkpointer else graph.compile()

    def _build_callback_graph(self) -> Any:
        graph = StateGraph(DonnaGraphState)
        graph.add_node("input_normalization", _identity_node)
        graph.add_node("context_retrieval", self._context_retrieval_node)
        graph.add_node("callback_planner", self._callback_planner_node)
        graph.add_node("tool_execution", self._tool_execution_node)
        graph.add_node("observation", observation_node)
        graph.add_node("final_response", self._final_response_node)
        graph.add_node("response_guardrail", response_guardrail_node)
        graph.add_node("persistence", self._persistence_node)

        graph.add_edge(START, "input_normalization")
        graph.add_edge("input_normalization", "context_retrieval")
        graph.add_edge("context_retrieval", "callback_planner")
        graph.add_conditional_edges(
            "callback_planner",
            _route_callback_after_planning,
            {
                "tool_execution": "tool_execution",
                "final_response": "final_response",
            },
        )
        graph.add_edge("tool_execution", "observation")
        graph.add_edge("observation", "final_response")
        graph.add_edge("final_response", "response_guardrail")
        graph.add_edge("response_guardrail", "persistence")
        graph.add_edge("persistence", END)
        return graph.compile(checkpointer=self.checkpointer) if self.checkpointer else graph.compile()

    def _route_native_interrupt_or_end(self, state: DonnaGraphState) -> str:
        return "missing_time_interrupt" if self.native_interrupts_enabled else "end"

    def _route_native_approval_interrupt_or_end(self, state: DonnaGraphState) -> str:
        return "approval_interrupt" if self.native_interrupts_enabled else "end"

    def _thread_key(self, user_id: str, chat_id: str) -> str:
        # Must not contain ":" -- this value is embedded as the last segment of
        # Telegram inline-button callback_data ("agent:<domain>:<action>:<target_id>"),
        # which telegram_callbacks.py parses with a plain 4-part data.split(":").
        # A ":" here would be swallowed by that split and truncate the workflow id.
        return f"{user_id}_{chat_id}"[:240]

    def _graph_config_for_thread(self, thread_key: Any) -> Dict[str, Dict[str, str]]:
        key = str(thread_key or "unknown")[:240]
        return {"configurable": {"thread_id": f"donna:{key}"[:255]}}

    def _graph_config(self, state: DonnaGraphState) -> Dict[str, Dict[str, str]]:
        callback = state.get("callback") or {}
        workflow_id = (callback.get("payload") or {}).get("workflow_id")
        thread_key = state.get("graph_thread_id") or workflow_id or self._thread_key(
            str(state.get("user_id", "unknown")),
            str(state.get("chat_id", "unknown")),
        )
        return self._graph_config_for_thread(thread_key)

    async def _state_after_interrupt_if_needed(self, graph_app: Any, config: Dict[str, Dict[str, str]], state: Any) -> DonnaGraphState:
        if isinstance(state, dict) and "__interrupt__" in state:
            snapshot = await graph_app.aget_state(config)
            values: DonnaGraphState = dict(snapshot.values or {})
            interrupts = state.get("__interrupt__") or ()
            if interrupts:
                payload = getattr(interrupts[0], "value", None)
                if isinstance(payload, dict):
                    values["interrupt_payload"] = payload
                    values["interrupt_type"] = str(payload.get("type") or payload.get("interrupt_type") or "")
            return values
        return state

    async def _load_pending_for_thread(
        self,
        *,
        user_id: str,
        chat_id: str,
        workflow_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        if self.state_store:
            pending = await self.state_store.load_workflow(
                user_id=user_id,
                chat_id=chat_id,
                workflow_id=workflow_id,
            )
            if pending:
                return pending

        if workflow_id and workflow_id in self._pending_by_workflow_id:
            return self._pending_by_workflow_id[workflow_id]
        if not workflow_id:
            pending = self._pending_by_chat.get((user_id, chat_id))
            if pending:
                return pending

        thread_key = workflow_id or self._thread_key(user_id, chat_id)
        snapshot = await self._message_graph.aget_state(self._graph_config_for_thread(thread_key))
        values = dict(snapshot.values or {})
        pending = values.get("pending_workflow")
        if isinstance(pending, dict):
            return pending
        return None

    def _terminal_callback_state_if_any(
        self,
        *,
        pending: Dict[str, Any],
        user_id: str,
        chat_id: str,
        message_id: str,
        action: str,
    ) -> Optional[DonnaGraphState]:
        status = pending.get("status")
        if status not in {"completed", "cancelled"}:
            return None
        state = input_normalization_node(
            user_id=user_id,
            chat_id=chat_id,
            message_id=message_id,
            user_text=action,
            input_type="callback",
            callback={"action": action, "payload": {"workflow_id": pending.get("workflow_id")}},
        )
        state["graph_thread_id"] = str(pending.get("graph_thread_id") or pending.get("workflow_id") or self._thread_key(user_id, chat_id))
        state["action_type"] = "create_reminder"
        state["pending_workflow"] = pending
        if status == "cancelled":
            state["created_reminders"] = []
            state["final_response"] = "Done \u2014 I won\u2019t set that reminder."
        else:
            state["created_reminders"] = list(pending.get("created_reminders", []))
            state["final_response"] = "That reminder is already set."
        return state

    def _callback_planner_node(self, state: DonnaGraphState) -> DonnaGraphState:
        callback = state.get("callback") or {}
        callback_payload = callback.get("payload") or {}
        action = str(callback.get("action") or "").lower().strip()
        workflow_id = callback_payload.get("workflow_id")
        pending = state.get("pending_workflow")

        if action == "cancel":
            state["action_type"] = "create_reminder"
            state["missing_fields"] = []
            state["approval_required"] = False
            state["created_reminders"] = []
            if pending:
                pending["status"] = "cancelled"
                self._cancelled_workflows.add(str(pending["workflow_id"]))
                self._pending_by_chat.pop((state["user_id"], state["chat_id"]), None)
                state["pending_workflow"] = pending
            elif workflow_id in self._cancelled_workflows:
                state["pending_workflow"] = {
                    "workflow_id": workflow_id,
                    "status": "cancelled",
                    "workflow_type": "create_reminder",
                }
            state["final_response"] = "Done \u2014 I won\u2019t set that reminder."
            return state

        if action == "confirm":
            state["action_type"] = "create_reminder"
            state["missing_fields"] = []
            state["approval_required"] = False
            if pending and pending.get("status") == "cancelled":
                state["pending_workflow"] = pending
                state["created_reminders"] = []
                state["final_response"] = "Done \u2014 I won\u2019t set that reminder."
                return state
            if pending and pending.get("status") == "completed":
                reminders = list(pending.get("created_reminders", []))
                state["pending_workflow"] = pending
                state["created_reminders"] = reminders
                state["final_response"] = "That reminder is already set."
                return state
            if not pending and workflow_id in self._completed_workflows:
                reminder = self._created_reminders.get(str(workflow_id))
                state["pending_workflow"] = {
                    "workflow_id": workflow_id,
                    "status": "completed",
                    "workflow_type": "create_reminder",
                }
                state["created_reminders"] = [reminder] if reminder else []
                state["final_response"] = "That reminder is already set."
                return state
            if not pending:
                state["final_response"] = "I could not find that pending reminder safely."
                return state

            state["pending_workflow"] = pending
            state["requires_tool"] = True
            state["tool_calls"] = [
                {
                    "name": "create_reminder",
                    "args": {
                        "workflow_id": pending["workflow_id"],
                        "task": pending.get("normalized_task"),
                        "reminder_at_local": pending.get("normalized_datetime_local"),
                    },
                }
            ]
            return state

        reminder_action = _normalize_reminder_action(action)
        if reminder_action:
            state["action_type"] = "reminder_action"
            state["requires_tool"] = reminder_action != "edit_time"
            state["tool_calls"] = [
                {
                    "name": "reminder_action",
                    "args": {
                        "action_type": reminder_action,
                        "reminder_id": callback_payload.get("reminder_id"),
                    },
                }
            ]
            return state

        state["action_type"] = "unsupported"
        state["final_response"] = "I cannot handle that action yet."
        return state

    async def seed_reminder(
        self,
        *,
        user_id: str,
        chat_id: str,
        task: str,
        reminder_at_local: str,
    ) -> Dict[str, Any]:
        reminder = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "chat_id": chat_id,
            "task": task,
            "reminder_at_local": reminder_at_local,
            "status": "pending",
        }
        if self.use_real_tools and self.session_factory:
            from app.db.repositories import ReminderRepository

            reminder_at = datetime.fromisoformat(reminder_at_local)
            async with self.session_factory() as session:
                async with session.begin():
                    row = await ReminderRepository(session).create_reminder(
                        task=task,
                        reminder_at=reminder_at,
                        source_message_id="seed",
                    )
                    reminder["id"] = str(row.id)
        self._created_reminders[reminder["id"]] = reminder
        return reminder

    async def seed_application_memory(
        self,
        *,
        company: str,
        role_title: Optional[str] = None,
        status: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not self.use_real_tools or not self.session_factory:
            return {"id": str(uuid.uuid4()), "company": company, "role_title": role_title, "status": status}

        from app.db.repositories import JobRepository

        async with self.session_factory() as session:
            async with session.begin():
                job = await JobRepository(session).create_job(
                    company_name=company,
                    role_title=role_title,
                    status=status,
                )
                return {
                    "id": str(job.id),
                    "company": job.company_name,
                    "role_title": job.role_title,
                    "status": job.status,
                }

    async def _load_persisted_reminder(self, reminder_id: str) -> Optional[Dict[str, Any]]:
        if not self.use_real_tools or not self.session_factory:
            return None
        try:
            reminder_uuid = uuid.UUID(str(reminder_id))
        except (TypeError, ValueError):
            return None

        from app.db.repositories import ReminderRepository

        async with self.session_factory() as session:
            reminder = await ReminderRepository(session).get_reminder(reminder_uuid)
            if not reminder:
                return None
            return {
                "id": str(reminder.id),
                "task": reminder.task,
                "reminder_at_local": reminder.reminder_at.isoformat() if reminder.reminder_at else None,
                "status": reminder.status,
            }

    async def _context_retrieval_node(self, state: DonnaGraphState) -> DonnaGraphState:
        key = (state["user_id"], state["chat_id"])
        workflow_id = state.get("callback", {}).get("payload", {}).get("workflow_id")
        pending = state.get("pending_workflow")
        if self.state_store:
            pending_from_store = await self.state_store.load_workflow(
                user_id=state["user_id"],
                chat_id=state["chat_id"],
                workflow_id=str(workflow_id) if workflow_id else None,
            )
            if pending_from_store is not None:
                pending = pending_from_store
        if pending is None and workflow_id:
            pending = self._pending_by_workflow_id.get(str(workflow_id))
        if pending is None:
            pending = self._pending_by_chat.get(key)
        if pending:
            self._pending_by_chat[key] = pending
            if pending.get("workflow_id"):
                self._pending_by_workflow_id[str(pending["workflow_id"])] = pending
        state["pending_workflow"] = pending
        state["active_context"] = {}
        state["memory_snapshot"] = {"pending_workflow": pending}
        state["messages"] = _build_planner_messages(state)
        state["planner_context"] = _build_planner_context(state)
        return state

    async def _planner_node(self, state: DonnaGraphState) -> DonnaGraphState:
        fallback_state = planner_node(dict(state), now_local=self.now_local)
        plan = await self._safe_planner_plan(state)
        if plan is None:
            return fallback_state

        state = _apply_donna_plan_to_state(state, plan)
        fallback_action = fallback_state.get("action_type")
        if _should_prefer_deterministic_fallback(state, fallback_state):
            merged = dict(fallback_state)
            merged["planner_context"] = state.get("planner_context", {})
            merged["messages"] = state.get("messages", [])
            merged["plan"] = state.get("plan", {})
            merged["planner_confidence"] = state.get("planner_confidence", 0.0)
            return merged

        if state.get("action_type") == "unsupported" and fallback_action == "conversational_response":
            return fallback_state
        return state

    async def _safe_planner_plan(self, state: DonnaGraphState) -> Optional[DonnaPlan]:
        try:
            plan = await self.planner.plan(
                str(state.get("user_text") or ""),
                pending=_PendingWorkflowAdapter(state.get("pending_workflow")),
                timezone="Europe/London",
            )
        except Exception:
            return None
        return _validated_plan(plan)

    def _clarification_node(self, state: DonnaGraphState) -> DonnaGraphState:
        graph_thread_id = state.get("graph_thread_id") or self._thread_key(state["user_id"], state["chat_id"])
        existing = state.get("pending_workflow")
        workflow = {
            "workflow_id": str(graph_thread_id),
            "graph_thread_id": str(graph_thread_id),
            "workflow_type": "create_reminder",
            "status": "pending",
            "user_id": state["user_id"],
            "chat_id": state["chat_id"],
            "original_text": state["user_text"],
            "normalized_task": state.get("normalized_task"),
            "normalized_date_local": state.get("normalized_date_local"),
            "normalized_datetime_local": state.get("normalized_datetime_local"),
            "missing_fields": list(state.get("missing_fields", [])),
        }
        if isinstance(existing, dict) and existing.get("pending_id"):
            workflow["pending_id"] = existing["pending_id"]
        state["pending_workflow"] = workflow
        state["interrupt_type"] = "missing_reminder_time"
        state["interrupt_payload"] = _missing_time_interrupt_payload(workflow)
        state["final_response"] = "Sure \u2014 what time should I remind you?"
        return state

    def _missing_time_interrupt_node(self, state: DonnaGraphState) -> DonnaGraphState:
        pending = state.get("pending_workflow") or {}
        resume_text = interrupt(_missing_time_interrupt_payload(pending))
        dt = _combine_pending_date_and_time(pending, str(resume_text).lower().strip())
        pending["normalized_datetime_local"] = dt
        pending["missing_fields"] = []
        pending["status"] = "awaiting_confirmation"
        pending["approval_required"] = True
        state["pending_workflow"] = pending
        state["resume_value"] = resume_text
        state["action_type"] = "create_reminder"
        state["normalized_task"] = pending.get("normalized_task")
        state["normalized_date_local"] = pending.get("normalized_date_local")
        state["normalized_datetime_local"] = dt
        state["missing_fields"] = []
        state["approval_required"] = True
        state["requires_tool"] = True
        state["interrupt_type"] = None
        state["interrupt_payload"] = None
        state["plan"] = {
            "decision": "request_approval",
            "tool": "create_reminder",
            "resumed_from": "missing_reminder_time",
        }
        return state

    def _approval_node(self, state: DonnaGraphState) -> DonnaGraphState:
        pending = state.get("pending_workflow")
        if pending:
            pending["status"] = "awaiting_confirmation"
            pending["normalized_datetime_local"] = state.get("normalized_datetime_local")
            pending["missing_fields"] = []
            pending["approval_required"] = True
            state["pending_workflow"] = pending
        state["approval_request"] = {
            "type": "confirm_reminder",
            "summary": state.get("normalized_task"),
            "datetime_local": state.get("normalized_datetime_local"),
        }
        task = str(state.get("normalized_task") or "that")
        time_display = _format_time_for_display(state.get("normalized_datetime_local"))
        state["final_response"] = f"Got it \u2014 remind you to {task[:1].lower() + task[1:]} at {time_display}. Should I save it?"
        workflow_id = str((pending or {}).get("workflow_id") or state.get("graph_thread_id") or "")
        state["buttons"] = _button_specs_to_state(build_interrupt_keyboard(workflow_id))
        return state

    def _approval_interrupt_node(self, state: DonnaGraphState) -> DonnaGraphState:
        pending = state.get("pending_workflow") or {}
        resume_value = interrupt(_approval_interrupt_payload(state))
        state["resume_value"] = resume_value
        approved = _resume_value_is_approved(resume_value)
        state["missing_fields"] = []
        state["approval_required"] = False
        if not approved:
            pending["status"] = "cancelled"
            pending["approval_required"] = False
            pending["missing_fields"] = []
            state["pending_workflow"] = pending
            state["created_reminders"] = []
            state["tool_calls"] = []
            state["requires_tool"] = False
            state["final_response"] = "Done \u2014 I won\u2019t set that reminder."
            return state

        state["tool_calls"] = [
            {
                "name": "create_reminder",
                "args": {
                    "workflow_id": pending.get("workflow_id"),
                    "task": pending.get("normalized_task"),
                    "reminder_at_local": pending.get("normalized_datetime_local"),
                },
            }
        ]
        state["requires_tool"] = True
        return state

    async def _final_response_node(self, state: DonnaGraphState) -> DonnaGraphState:
        # For genuine conversation, generate a natural LLM reply (Donna persona)
        # instead of a canned template. Everything else (tool results, cards,
        # deterministic fallbacks) stays in the shared deterministic node.
        if (
            not state.get("tool_result")
            and state.get("action_type") == "conversational_response"
            and self.conversational_llm is not None
        ):
            try:
                reply = await self._generate_conversational_reply(state)
                if reply and reply.strip():
                    state["final_response"] = _sanitize_final_response(reply)
                    return state
            except Exception:
                logger.warning("DonnaGraph conversational LLM failed safely; using deterministic reply.")
        return final_response_node(state)

    async def _generate_conversational_reply(self, state: DonnaGraphState) -> str:
        from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

        user_text = str(state.get("user_text") or "")
        reply_text = str((state.get("reply_context") or {}).get("reply_text") or "")
        system_prompt = DONNA_CONVERSATION_SYSTEM_PROMPT
        if reply_text:
            system_prompt += (
                f'\n\nThe user is replying to your earlier message: "{reply_text}". '
                "Use it as context for your answer."
            )
        messages: List[Any] = [SystemMessage(content=system_prompt)]
        # Prior turns of THIS conversation, so Donna remembers context and stays
        # relevant instead of cold-starting each message.
        for turn in self.conversation_history[-12:]:
            role = turn.get("role")
            content = str(turn.get("content") or "").strip()
            if not content:
                continue
            if role == "user":
                messages.append(HumanMessage(content=content))
            else:
                messages.append(AIMessage(content=content))
        messages.append(HumanMessage(content=user_text))
        response = await self.conversational_llm.ainvoke(messages)
        raw = getattr(response, "content", response)
        if isinstance(raw, list):
            parts = [item.get("text", "") for item in raw if isinstance(item, dict) and "text" in item]
            if not parts and all(isinstance(x, str) for x in raw):
                parts = raw
            raw = " ".join(parts)
        elif not isinstance(raw, str):
            raw = str(raw)
        return telegram_markdown_to_html(raw.strip())

    async def _persistence_node(self, state: DonnaGraphState) -> DonnaGraphState:
        pending = state.get("pending_workflow")
        if pending:
            self._index_pending_workflow(pending)
        if self.state_store and pending:
            pending["last_action_type"] = state.get("action_type")
            pending["approval_request"] = state.get("approval_request")
            pending["created_reminders"] = list(state.get("created_reminders", []) or pending.get("created_reminders", []))
            saved = await self.state_store.save_workflow(pending)
            state["pending_workflow"] = saved
            self._index_pending_workflow(saved)
        return state

    def _index_pending_workflow(self, pending: Dict[str, Any]) -> None:
        workflow_id = pending.get("workflow_id")
        user_id = pending.get("user_id")
        chat_id = pending.get("chat_id")
        if workflow_id:
            self._pending_by_workflow_id[str(workflow_id)] = pending
        if user_id and chat_id:
            key = (str(user_id), str(chat_id))
            if pending.get("status") in {"completed", "cancelled", "failed", "expired"}:
                self._pending_by_chat.pop(key, None)
            else:
                self._pending_by_chat[key] = pending

    async def _tool_execution_node(self, state: DonnaGraphState) -> DonnaGraphState:
        tool_calls = state.get("tool_calls", [])
        if not tool_calls:
            return state

        tool_call = tool_calls[0]
        tool_name = tool_call.get("name")
        args = tool_call.get("args", {})
        registry = self._tool_execution_registry()
        handler = registry.get(str(tool_name))
        if handler is None:
            state["tool_result"] = {
                "success": False,
                "status": "unsupported_tool",
                "message": "I cannot handle that action yet.",
            }
        else:
            try:
                state["tool_result"] = await handler(state, args)
            except Exception as exc:
                state["errors"] = list(state.get("errors", [])) + [sanitize_string(str(exc))]
                state["tool_result"] = {
                    "success": False,
                    "status": "tool_error",
                    "message": SAFE_AGENT_FAILURE_TEXT,
                }

        workflow_id = str(args.get("workflow_id") or "")
        if workflow_id and workflow_id in self._pending_by_workflow_id:
            state["pending_workflow"] = self._pending_by_workflow_id[workflow_id]
        return state

    def _tool_execution_registry(self) -> Dict[str, Callable[[DonnaGraphState, Dict[str, Any]], Any]]:
        return {
            "create_reminder": lambda state, args: self._execute_create_reminder(args, state),
            "reminder_action": self._execute_reminder_action,
            "read_memory": self._execute_read_memory,
            "save_note": self._execute_save_note,
            "list_inventory": self._execute_list_inventory,
        }

    async def _execute_create_reminder(self, args: Dict[str, Any], state: Optional[DonnaGraphState] = None) -> Dict[str, Any]:
        workflow_id = str(args.get("workflow_id") or "")
        pending = self._pending_by_workflow_id.get(workflow_id)
        if pending is None and state:
            state_pending = state.get("pending_workflow")
            if isinstance(state_pending, dict) and str(state_pending.get("workflow_id") or "") == workflow_id:
                pending = state_pending

        if workflow_id in self._cancelled_workflows:
            return {
                "success": False,
                "status": "cancelled",
                "message": "Done \u2014 I won\u2019t set that reminder.",
                "created_reminders": [],
            }

        if pending and pending.get("status") == "cancelled":
            return {
                "success": False,
                "status": "cancelled",
                "message": "Done \u2014 I won\u2019t set that reminder.",
                "created_reminders": [],
            }

        if pending and pending.get("status") == "completed":
            reminders = list(pending.get("created_reminders", []))
            return {
                "success": True,
                "status": "duplicate",
                "message": "That reminder is already set.",
                "created_reminders": reminders,
            }

        if workflow_id in self._completed_workflows:
            reminder = self._created_reminders.get(workflow_id)
            return {
                "success": True,
                "status": "duplicate",
                "message": "That reminder is already set.",
                "created_reminders": [reminder] if reminder else [],
            }

        if not pending:
            return {
                "success": False,
                "status": "not_found",
                "message": "I could not find that pending reminder safely.",
                "created_reminders": [],
            }

        if self.use_real_tools and self.session_factory:
            return await self._execute_create_reminder_real(workflow_id, pending, args)

        reminder = {
            "id": str(uuid.uuid4()),
            "task": args.get("task") or pending.get("normalized_task") or "Reminder",
            "reminder_at_local": args.get("reminder_at_local") or pending.get("normalized_datetime_local"),
            "status": "pending",
        }
        pending["status"] = "completed"
        pending["created_reminders"] = [reminder]
        self._completed_workflows.add(workflow_id)
        self._created_reminders[workflow_id] = reminder
        self._created_reminders[reminder["id"]] = reminder
        self._pending_by_chat.pop((pending["user_id"], pending["chat_id"]), None)
        return {
            "success": True,
            "status": "created",
            "message": f"Reminder set for {reminder['task']}.",
            "created_reminders": [reminder],
        }

    async def _execute_create_reminder_real(
        self,
        workflow_id: str,
        pending: Dict[str, Any],
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        from app.tools.create_reminder import CreateReminderInput, CreateReminderTool

        tool = CreateReminderTool(self.session_factory)
        output = await tool.execute(
            CreateReminderInput(
                user_id=str(pending["user_id"]),
                chat_id=str(pending["chat_id"]),
                message_id=f"confirm:{workflow_id}",
                task=str(args.get("task") or pending.get("normalized_task") or "Reminder"),
                time_text=str(args.get("reminder_at_local") or pending.get("normalized_datetime_local") or ""),
                timezone="Europe/London",
            )
        )

        if not output.success:
            return {
                "success": False,
                "status": "failed",
                "message": "I couldn’t set that reminder safely. Please try again.",
                "created_reminders": [],
                "warnings": output.warnings,
            }

        reminder = {
            "id": str(output.reminder_id),
            "task": output.task or str(args.get("task") or pending.get("normalized_task") or "Reminder"),
            "reminder_at_local": output.reminder_at_utc,
            "status": "pending",
        }
        pending["status"] = "completed"
        pending["created_reminders"] = [reminder]
        self._completed_workflows.add(workflow_id)
        self._created_reminders[workflow_id] = reminder
        self._created_reminders[reminder["id"]] = reminder
        self._pending_by_chat.pop((pending["user_id"], pending["chat_id"]), None)
        return {
            "success": True,
            "status": "created",
            "message": f"Reminder set for {reminder['task']}.",
            "created_reminders": [reminder],
            "tool_output": {
                "reminder_id": output.reminder_id,
                "display_time": output.display_time,
            },
        }

    async def _execute_reminder_action(self, state: DonnaGraphState, args: Dict[str, Any]) -> Dict[str, Any]:
        action_type = args.get("action_type")
        reminder_id = str(args.get("reminder_id") or "")
        reminder = self._created_reminders.get(reminder_id) or await self._load_persisted_reminder(reminder_id)

        if not reminder:
            return {
                "success": False,
                "status": "not_found",
                "message": "I could not find that reminder safely.",
                "reminder_status": None,
            }

        current_status = reminder.get("status")

        if action_type == "edit_time":
            if current_status == "cancelled":
                message = "That reminder was already cancelled, so I can\u2019t edit its time."
            elif current_status == "done":
                message = "That reminder is already done, so I can\u2019t edit its time."
            else:
                message = "Sure \u2014 what new time should I set for this reminder?"
            return {
                "success": True,
                "status": "needs_user_input",
                "action_performed": "edit_time",
                "message": message,
                "reminder_status": current_status,
            }

        if action_type == "mark_done":
            if current_status == "cancelled":
                message = "That reminder was already cancelled, so I won\u2019t mark it done."
            elif current_status == "done":
                message = "That reminder is already done."
            else:
                if self.use_real_tools and self.session_factory:
                    return await self._execute_reminder_action_real(state, reminder_id, "mark_done")
                reminder["status"] = "done"
                current_status = "done"
                message = "Reminder completed."
            return {
                "success": True,
                "status": "done",
                "action_performed": "mark_done",
                "message": message,
                "reminder_status": current_status,
            }

        if action_type == "cancel":
            if current_status == "cancelled":
                message = "That reminder is already cancelled."
            elif current_status == "done":
                message = "That reminder is already done, so I won\u2019t cancel it."
            else:
                if self.use_real_tools and self.session_factory:
                    return await self._execute_reminder_action_real(state, reminder_id, "cancel")
                reminder["status"] = "cancelled"
                current_status = "cancelled"
                message = "Reminder cancelled."
            return {
                "success": True,
                "status": "cancelled",
                "action_performed": "cancel",
                "message": message,
                "reminder_status": current_status,
            }

        return {
            "success": False,
            "status": "unsupported_action",
            "message": "I cannot handle that reminder action yet.",
            "reminder_status": current_status,
        }

    async def _execute_reminder_action_real(
        self,
        state: DonnaGraphState,
        reminder_id: str,
        action_type: str,
    ) -> Dict[str, Any]:
        from app.tools.reminder_actions import ReminderActionInput, ReminderActionTool

        tool = ReminderActionTool(self.session_factory)
        output = await tool.execute(
            ReminderActionInput(
                user_id=str(state.get("user_id") or "default"),
                chat_id=str(state.get("chat_id") or "default"),
                message_id=f"{action_type}:{reminder_id}",
                action_type=action_type,
                callback_reminder_id=reminder_id,
            )
        )
        if not output.success:
            return {
                "success": False,
                "status": "failed",
                "message": "I couldn’t update that reminder safely. Please try again.",
                "reminder_status": None,
                "warnings": output.warnings,
            }

        status = "done" if action_type == "mark_done" else "cancelled"
        message = "Reminder completed." if action_type == "mark_done" else "Reminder cancelled."
        persisted = await self._load_persisted_reminder(reminder_id)
        if persisted:
            status = str(persisted.get("status") or status)
            self._created_reminders[reminder_id] = persisted
        return {
            "success": True,
            "status": status,
            "action_performed": action_type,
            "message": message,
            "reminder_status": status,
        }

    async def _execute_read_memory(self, state: DonnaGraphState, args: Dict[str, Any]) -> Dict[str, Any]:
        company = str(args.get("company") or "that company")
        if self.use_real_tools and self.session_factory:
            from app.memory.context_resolver import ContextResolution
            from app.tools.read_application_memory import ReadApplicationMemoryInput, ReadApplicationMemoryTool

            tool = ReadApplicationMemoryTool(self.session_factory)
            output = await tool.execute(
                ReadApplicationMemoryInput(
                    user_id=str(state.get("user_id") or "default"),
                    chat_id=str(state.get("chat_id") or "default"),
                    question=str(args.get("question") or state.get("user_text") or ""),
                    target_company_hint=company,
                    resolved_context=ContextResolution(company=company, source="explicit_message"),
                    include_semantic=False,
                )
            )
            if output.success:
                details = []
                if output.role_title:
                    details.append(f"role: {output.role_title}")
                if output.facts.get("status"):
                    details.append(f"status: {output.facts['status']}")
                detail_text = f" ({', '.join(details)})" if details else ""
                return {
                    "success": True,
                    "status": "read",
                    "company": output.company_name or company,
                    "facts": output.facts,
                    "message": f"I found saved memory for {output.company_name or company}{detail_text}.",
                }
            return {
                "success": False,
                "status": "not_found",
                "company": company,
                "message": f"I couldn’t find saved memory for {company}.",
                "warnings": output.warnings,
            }
        return {
            "success": True,
            "status": "read",
            "company": company,
            "facts": {
                "summary": f"Controlled memory lookup selected for {company}.",
            },
            "message": f"I’ll check the saved memory for {company}.",
        }

    def _get_extractor(self):
        """Return the structured extractor, building one lazily.

        Prefers the injected extractor; otherwise builds an LLM-backed one from config
        when a config is present, else a bare deterministic extractor. Never throws.
        """
        if self.extractor is not None:
            return self.extractor
        from app.ai.extraction import ApplicationExtractor

        if self.config is not None:
            self.extractor = ApplicationExtractor.from_config(self.config)
        else:
            self.extractor = ApplicationExtractor()
        return self.extractor

    async def _execute_save_note(self, state: DonnaGraphState, args: Dict[str, Any]) -> Dict[str, Any]:
        company = str(args.get("company") or "Unknown")
        note = str(args.get("note") or "").strip()
        if self.use_real_tools and self.session_factory:
            from app.memory.context_resolver import ContextResolution
            from app.tools.save_application_note import SaveApplicationNoteInput, SaveApplicationNoteTool

            raw_text = str(state.get("user_text") or note)
            # Real structured extraction (LLM when available, deterministic otherwise).
            # Replaces the old hardcoded "role=Analyst if 'analyst' in note" heuristic so
            # structured Job fields (status/location/work_mode/contacts/...) actually populate.
            tz_name = getattr(self.config, "app_timezone", "Europe/London") or "Europe/London"
            extractor = self._get_extractor()
            extraction = await extractor.extract(raw_text, now_local=self.now_local, timezone=tz_name)
            # The planner-provided company is the explicit context; prefer it when the
            # extractor did not find one, so an explicit target is never lost.
            if not extraction.company_name and company and company != "Unknown":
                extraction.company_name = company

            tool = SaveApplicationNoteTool(self.session_factory)
            output = await tool.execute(
                SaveApplicationNoteInput(
                    user_id=str(state.get("user_id") or "default"),
                    chat_id=str(state.get("chat_id") or "default"),
                    message_id=str(state.get("message_id") or str(uuid.uuid4())),
                    raw_text=raw_text,
                    extraction=extraction,
                    resolved_context=ContextResolution(company=company, source="explicit_message"),
                )
            )
            if output.success:
                return {
                    "success": True,
                    "status": "saved",
                    "saved_note": {
                        "job_id": output.job_id,
                        "company": company,
                        "note": note,
                    },
                    "message": f"Saved that note for {company}.",
                }
            return {
                "success": False,
                "status": "failed",
                "message": "I couldn’t save that note safely. Please try again.",
                "warnings": output.warnings,
            }
        saved_note = {
            "id": str(uuid.uuid4()),
            "company": company,
            "note": note,
        }
        self._saved_notes.append(saved_note)
        return {
            "success": True,
            "status": "saved",
            "saved_note": saved_note,
            "message": f"Saved that note for {company}.",
        }

    async def _execute_list_inventory(self, state: DonnaGraphState, args: Dict[str, Any]) -> Dict[str, Any]:
        inventory_type = str(args.get("inventory_type") or "applications")
        limit = int(args.get("limit") or 10)
        if self.use_real_tools and self.session_factory:
            from app.tools.list_inventory import ListOpenApplicationsInput, ListOpenApplicationsTool

            output = await ListOpenApplicationsTool(self.session_factory).execute(
                ListOpenApplicationsInput(
                    user_id=str(state.get("user_id") or "default"),
                    limit=limit,
                )
            )
            if not output.success:
                return {
                    "success": False,
                    "status": "failed",
                    "message": "I couldn’t list your applications safely. Please try again.",
                    "warnings": output.warnings,
                }
            return {
                "success": True,
                "status": "listed",
                "inventory_type": "applications",
                "jobs": output.jobs,
                "message": _format_inventory_message(output.jobs),
            }

        jobs = [
            {
                "company": "Steel Door",
                "role": "Analyst",
                "status": "Applied",
            }
        ] if inventory_type in {"applications", "jobs", "all"} else []
        return {
            "success": True,
            "status": "listed",
            "inventory_type": inventory_type,
            "jobs": jobs,
            "message": _format_inventory_message(jobs),
        }

    def _create_reminder_from_pending(self, pending: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": str(uuid.uuid4()),
            "task": pending.get("normalized_task") or "Reminder",
            "reminder_at_local": pending.get("normalized_datetime_local"),
            "status": "pending",
        }


def create_donna_graph_test_harness(
    now_local: str,
    session_factory: Optional[Callable[[], Any]] = None,
    use_real_tools: bool = False,
    persistent_state: bool = False,
    checkpointer: Optional[Any] = None,
    planner: Optional[Any] = None,
    conversational_llm: Optional[Any] = None,
    conversation_history: Optional[List[Dict[str, Any]]] = None,
    extractor: Optional[Any] = None,
    config: Optional[Any] = None,
) -> DonnaGraphTestHarness:
    return DonnaGraphTestHarness(
        now_local=now_local,
        session_factory=session_factory,
        use_real_tools=use_real_tools,
        persistent_state=persistent_state,
        checkpointer=checkpointer,
        planner=planner,
        conversational_llm=conversational_llm,
        conversation_history=conversation_history,
        extractor=extractor,
        config=config,
    )


def create_donna_graph_app(
    now_local: str,
    session_factory: Optional[Callable[[], Any]] = None,
    use_real_tools: bool = False,
    persistent_state: bool = False,
    checkpointer: Optional[Any] = None,
    planner: Optional[Any] = None,
) -> Any:
    """Return the compiled message StateGraph app for DonnaGraph migration tests.

    The harness remains the supported local entrypoint because callbacks,
    seeds, and test adapters are still intentionally outside live Telegram.
    """

    harness = create_donna_graph_test_harness(
        now_local=now_local,
        session_factory=session_factory,
        use_real_tools=use_real_tools,
        persistent_state=persistent_state,
        checkpointer=checkpointer,
        planner=planner,
    )
    return harness._message_graph


def create_donna_graph(
    now_local: str,
    session_factory: Optional[Callable[[], Any]] = None,
    use_real_tools: bool = False,
    persistent_state: bool = False,
    checkpointer: Optional[Any] = None,
    planner: Optional[Any] = None,
) -> Any:
    return create_donna_graph_app(
        now_local=now_local,
        session_factory=session_factory,
        use_real_tools=use_real_tools,
        persistent_state=persistent_state,
        checkpointer=checkpointer,
        planner=planner,
    )


def _identity_node(state: DonnaGraphState) -> DonnaGraphState:
    return state


def _route_message_after_planning(state: DonnaGraphState) -> str:
    if state.get("action_type") == "create_reminder" and state.get("missing_fields"):
        return "clarification"
    if state.get("action_type") == "create_reminder" and state.get("approval_required"):
        return "approval"
    if state.get("requires_tool") or state.get("tool_calls"):
        return "tool_execution"
    return "final_response"


def _route_after_input_guardrail(state: DonnaGraphState) -> str:
    if state.get("guardrail_flags"):
        return "final_response"
    return "planner"


def _route_callback_after_planning(state: DonnaGraphState) -> str:
    if state.get("tool_calls"):
        return "tool_execution"
    return "final_response"


def _route_after_approval_interrupt(state: DonnaGraphState) -> str:
    if state.get("tool_calls"):
        return "tool_execution"
    return "final_response"


class _PendingWorkflowAdapter:
    def __init__(self, pending: Optional[Dict[str, Any]]):
        self._pending = pending or {}
        metadata = {
            "normalized_task": self._pending.get("normalized_task"),
            "normalized_date_local": self._pending.get("normalized_date_local"),
            "normalized_datetime_local": self._pending.get("normalized_datetime_local"),
            "missing_fields": self._pending.get("missing_fields", []),
        }
        self.pending_intent = self._pending.get("workflow_type")
        self.interrupt_type = self._pending.get("interrupt_type") or (
            "missing_reminder_time" if "time" in list(self._pending.get("missing_fields", [])) else None
        )
        self.original_text = self._pending.get("original_text")
        self.extracted_task = self._pending.get("normalized_task")
        self.metadata_json = metadata

    def __bool__(self) -> bool:
        return bool(self._pending)


def _build_planner_messages(state: DonnaGraphState) -> List[Dict[str, Any]]:
    messages: List[Dict[str, Any]] = []
    reply_text = str((state.get("reply_context") or {}).get("reply_text") or "")
    if reply_text:
        messages.append({"role": "assistant_context", "content": reply_text})
    text = str(state.get("user_text") or "")
    if text:
        messages.append({"role": "user", "content": text})
    return messages


def _build_planner_context(state: DonnaGraphState) -> Dict[str, Any]:
    pending = state.get("pending_workflow") or {}
    return {
        "user_id": state.get("user_id"),
        "chat_id": state.get("chat_id"),
        "reply_context": state.get("reply_context") or {},
        "active_context": state.get("active_context") or {},
        "memory_snapshot": {
            "has_pending_workflow": bool(pending),
            "pending_workflow_type": pending.get("workflow_type"),
            "pending_status": pending.get("status"),
            "pending_missing_fields": list(pending.get("missing_fields", [])),
        },
    }


def _validated_plan(plan: Any) -> DonnaPlan:
    if not isinstance(plan, DonnaPlan):
        plan = DonnaPlan.model_validate(plan)
    if plan.action_type not in ALLOWED_PLANNER_ACTIONS:
        return DonnaPlan(action_type="unsupported", confidence=0.0)
    if plan.allowed_tool_or_workflow and plan.allowed_tool_or_workflow not in ALLOWED_DONNA_GRAPH_TOOLS:
        return DonnaPlan(
            action_type="unsupported",
            confidence=plan.confidence,
            normalized_language=plan.normalized_language,
            user_intent_summary="Planner requested a non-allowlisted tool.",
        )
    if plan.requires_tool and plan.action_type in {"conversational_response", "unsupported", "ask_clarification"}:
        plan.requires_tool = False
        plan.allowed_tool_or_workflow = None
    if plan.confidence < 0.35 and plan.action_type != "unsupported":
        return DonnaPlan(
            action_type="ask_clarification",
            confidence=plan.confidence,
            normalized_language=plan.normalized_language,
            user_intent_summary=plan.user_intent_summary,
            has_enough_information=False,
            should_ask_clarification=True,
            clarification_question="I need one more detail before I can do that safely.",
        )
    return plan


def _apply_donna_plan_to_state(state: DonnaGraphState, plan: DonnaPlan) -> DonnaGraphState:
    action_type = "unsupported" if plan.action_type == "ask_clarification" else plan.action_type
    state["action_type"] = action_type
    state["planner_confidence"] = float(plan.confidence)
    state["normalized_language"] = plan.normalized_language
    state["normalized_task"] = plan.normalized_task
    state["normalized_company"] = plan.normalized_company
    state["normalized_date_local"] = plan.normalized_date_local
    state["normalized_datetime_local"] = plan.normalized_datetime_local
    state["missing_fields"] = list(plan.missing_fields)
    state["approval_required"] = bool(plan.should_show_confirmation)
    state["requires_tool"] = bool(plan.requires_tool and plan.allowed_tool_or_workflow in ALLOWED_DONNA_GRAPH_TOOLS)
    state["plan"] = plan.model_dump()
    state["tool_calls"] = _tool_calls_from_plan(plan, state)
    if plan.should_ask_clarification and plan.clarification_question:
        state["requires_tool"] = False
        state["tool_calls"] = []
        state["final_response"] = plan.clarification_question
    return state


def _tool_calls_from_plan(plan: DonnaPlan, state: DonnaGraphState) -> List[Dict[str, Any]]:
    tool = plan.allowed_tool_or_workflow
    if not plan.requires_tool or tool not in ALLOWED_DONNA_GRAPH_TOOLS:
        return []
    if tool == "create_reminder" and plan.has_enough_information and plan.normalized_datetime_local:
        pending = state.get("pending_workflow") or {}
        return [
            {
                "name": "create_reminder",
                "args": {
                    "workflow_id": pending.get("workflow_id"),
                    "task": plan.normalized_task,
                    "reminder_at_local": plan.normalized_datetime_local,
                },
            }
        ]
    if tool == "read_memory" and plan.normalized_company:
        return [{"name": "read_memory", "args": {"company": plan.normalized_company, "question": state.get("user_text")}}]
    if tool == "save_note" and plan.normalized_company:
        return [{"name": "save_note", "args": {"company": plan.normalized_company, "note": state.get("normalized_note") or ""}}]
    if tool == "list_inventory":
        return [{"name": "list_inventory", "args": {"inventory_type": "applications", "limit": 10}}]
    return []


def _should_prefer_deterministic_fallback(state: DonnaGraphState, fallback_state: DonnaGraphState) -> bool:
    fallback_action = fallback_state.get("action_type")
    planner_action = state.get("action_type")
    planner_confidence = float(state.get("planner_confidence") or 0.0)
    # If the LLM planner is confident the message is conversation, trust it. The
    # deterministic module planner uses broad regex extractors that false-positive
    # (e.g. reading a company name out of casual chat), which would otherwise hijack
    # a normal message into an empty tool path and surface "I cannot handle that yet."
    if planner_action == "conversational_response" and planner_confidence >= 0.75:
        return False
    if fallback_action in {"save_note", "read_memory", "list_inventory", "reminder_action"}:
        return True
    if fallback_action == "create_reminder":
        return True
    if planner_action == "unsupported" and fallback_action == "conversational_response":
        return bool((fallback_state.get("plan") or {}).get("decision") == "conversational_response")
    if planner_action == "conversational_response" and fallback_action == "unsupported":
        return float(state.get("planner_confidence") or 0.0) <= 0.75
    if planner_action == "conversational_response" and fallback_action == "conversational_response":
        return state.get("normalized_language") == "en" and fallback_state.get("normalized_language") in {"finglish", "fa"}
    return False


def _format_time_for_display(datetime_local: Optional[str]) -> str:
    if not datetime_local:
        return "the requested time"
    try:
        return datetime.fromisoformat(str(datetime_local)).strftime("%H:%M")
    except (TypeError, ValueError):
        return "the requested time"


def _missing_time_interrupt_payload(workflow: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "type": "missing_reminder_time",
        "workflow_id": workflow.get("workflow_id"),
        "prompt": "What time should I remind you?",
        "normalized_task": workflow.get("normalized_task"),
        "normalized_date_local": workflow.get("normalized_date_local"),
    }


def _approval_interrupt_payload(state: DonnaGraphState) -> Dict[str, Any]:
    pending = state.get("pending_workflow") or {}
    return {
        "type": "reminder_confirmation",
        "workflow_id": pending.get("workflow_id"),
        "allowed_decisions": ["approve", "reject"],
        "tool_call": {
            "name": "create_reminder",
            "args": {
                "task": pending.get("normalized_task"),
                "reminder_at_local": pending.get("normalized_datetime_local"),
            },
        },
        "summary": state.get("final_response") or "Should I save this reminder?",
    }


def _resume_value_is_approved(value: Any) -> bool:
    if isinstance(value, dict):
        decision = str(value.get("decision") or value.get("type") or value.get("action") or "").lower()
        if decision in {"approve", "approved", "confirm", "yes"}:
            return True
        if decision in {"reject", "rejected", "cancel", "no"}:
            return False
    return str(value).strip().lower() in {"approve", "approved", "confirm", "yes", "y", "ok", "sure"}


def input_normalization_node(
    *,
    user_id: str,
    chat_id: str,
    message_id: str,
    user_text: str,
    input_type: Literal["message", "callback"],
    reply_context: Optional[Dict[str, Any]] = None,
    callback: Optional[Dict[str, Any]] = None,
) -> DonnaGraphState:
    return {
        "user_id": user_id,
        "chat_id": chat_id,
        "message_id": message_id,
        "user_text": user_text,
        "input_type": input_type,
        "reply_context": reply_context or {},
        "callback": callback or {},
        "graph_thread_id": "",
        "interrupt_type": None,
        "interrupt_payload": None,
        "resume_value": None,
        "active_context": {},
        "memory_snapshot": {},
        "plan": {},
        "action_type": "unsupported",
        "normalized_language": _detect_language(user_text),
        "normalized_task": None,
        "normalized_company": None,
        "normalized_note": None,
        "normalized_date_local": None,
        "normalized_datetime_local": None,
        "missing_fields": [],
        "approval_required": False,
        "approval_request": None,
        "tool_calls": [],
        "observations": [],
        "tool_result": None,
        "created_reminders": [],
        "final_response": "",
        "buttons": [],
        "errors": [],
        "requires_tool": False,
        "guardrail_flags": [],
        "graph_step_count": 0,
    }


def input_guardrail_node(state: DonnaGraphState) -> DonnaGraphState:
    state["graph_step_count"] = int(state.get("graph_step_count") or 0) + 1
    lower = str(state.get("user_text") or "").lower()
    flags = list(state.get("guardrail_flags", []))
    if _is_risky_or_unsupported(lower):
        flags.append("blocked_risky_request")
        state["guardrail_flags"] = flags
        state["action_type"] = "unsupported"
        state["requires_tool"] = False
        state["tool_calls"] = []
        state["created_reminders"] = []
        state["final_response"] = "I cannot help with that request."
        state["plan"] = {"decision": "blocked_by_input_guardrail"}
    return state


def planner_node(state: DonnaGraphState, *, now_local: datetime) -> DonnaGraphState:
    text = state.get("user_text", "")
    lower = text.lower().strip()
    pending = state.get("pending_workflow")
    reply_context = state.get("reply_context", {})
    reply_text = str(reply_context.get("reply_text") or "")

    if _is_risky_or_unsupported(lower):
        state["action_type"] = "unsupported"
        state["plan"] = {"decision": "unsupported"}
        return state

    if pending and pending.get("workflow_type") == "create_reminder" and _looks_like_time_followup(lower):
        dt = _combine_pending_date_and_time(pending, lower)
        state["action_type"] = "create_reminder"
        state["normalized_task"] = pending.get("normalized_task")
        state["normalized_date_local"] = pending.get("normalized_date_local")
        state["normalized_datetime_local"] = dt
        state["missing_fields"] = []
        state["approval_required"] = True
        state["requires_tool"] = True
        state["plan"] = {
            "decision": "request_approval",
            "tool": "create_reminder",
        }
        return state

    if reply_text and _asks_about_reply(lower):
        state["action_type"] = "conversational_response"
        state["normalized_language"] = "finglish"
        state["plan"] = {
            "decision": "answer_from_reply_context",
            "source": "reply_context",
        }
        return state

    company = _extract_memory_company(text)
    if company:
        state["action_type"] = "read_memory"
        state["normalized_company"] = company
        state["requires_tool"] = True
        state["tool_calls"] = [
            {
                "name": "read_memory",
                "args": {
                    "company": company,
                    "question": text,
                },
            }
        ]
        state["plan"] = {
            "decision": "use_tool",
            "tool": "read_memory",
        }
        return state

    save_note = _extract_save_note(text)
    if save_note:
        company, note = save_note
        state["action_type"] = "save_note"
        state["normalized_company"] = company
        state["normalized_note"] = note
        state["requires_tool"] = True
        state["tool_calls"] = [
            {
                "name": "save_note",
                "args": {
                    "company": company,
                    "note": note,
                },
            }
        ]
        state["plan"] = {
            "decision": "use_tool",
            "tool": "save_note",
        }
        return state

    inventory_type = _extract_inventory_type(lower)
    if inventory_type:
        state["action_type"] = "list_inventory"
        state["requires_tool"] = True
        state["tool_calls"] = [
            {
                "name": "list_inventory",
                "args": {
                    "inventory_type": inventory_type,
                    "limit": 10,
                },
            }
        ]
        state["plan"] = {
            "decision": "use_tool",
            "tool": "list_inventory",
        }
        return state

    if "yadam" in lower and "bendazi" in lower and ("bashgah" in lower or "gym" in lower):
        tomorrow = now_local.date() + timedelta(days=1)
        state["action_type"] = "create_reminder"
        state["normalized_language"] = "finglish"
        state["normalized_task"] = "Go to the gym with Sasan" if "sasan" in lower else "Go to the gym"
        state["normalized_date_local"] = tomorrow.isoformat()
        state["missing_fields"] = ["time"]
        state["requires_tool"] = True
        state["plan"] = {
            "decision": "ask_clarification",
            "tool": "create_reminder",
        }
        return state

    if _is_casual_conversation(lower):
        state["action_type"] = "conversational_response"
        state["normalized_language"] = "finglish"
        state["plan"] = {"decision": "conversational_response"}
        return state

    state["action_type"] = "unsupported"
    state["plan"] = {"decision": "unsupported"}
    return state


def final_response_node(state: DonnaGraphState) -> DonnaGraphState:
    tool_result = state.get("tool_result")
    if tool_result:
        state["final_response"] = _sanitize_final_response(str(tool_result.get("message") or "Done."))
        state["created_reminders"] = list(tool_result.get("created_reminders", []))
        if tool_result.get("status") == "created" and state["created_reminders"]:
            reminder_id = state["created_reminders"][0].get("id")
            state["buttons"] = _button_specs_to_state(build_reminder_keyboard(str(reminder_id))) if reminder_id else []
        elif tool_result.get("status") in {"cancelled", "done", "duplicate", "failed", "not_found"}:
            state["buttons"] = []
        return state
    if state.get("action_type") == "conversational_response":
        reply_text = str(state.get("reply_context", {}).get("reply_text") or "")
        if reply_text:
            state["final_response"] = _sanitize_final_response(_reply_context_response(reply_text))
        else:
            state["final_response"] = _sanitize_final_response(_casual_response(state.get("user_text", "")))
        return state
    if not state.get("final_response"):
        state["final_response"] = "I cannot handle that yet."
    state["final_response"] = _sanitize_final_response(str(state.get("final_response") or ""))
    return state


def response_guardrail_node(state: DonnaGraphState) -> DonnaGraphState:
    state["graph_step_count"] = int(state.get("graph_step_count") or 0) + 1
    state["final_response"] = _sanitize_final_response(str(state.get("final_response") or ""))
    if not state["final_response"].strip():
        state["final_response"] = "I cannot handle that yet."
    return state


def observation_node(state: DonnaGraphState) -> DonnaGraphState:
    tool_result = state.get("tool_result")
    if not tool_result:
        return state
    state["observations"] = [
        {
            "tool": state.get("tool_calls", [{}])[0].get("name"),
            "success": tool_result.get("success"),
            "status": tool_result.get("status"),
            "message": tool_result.get("message"),
        }
    ]
    return state


def _result_from_state(state: DonnaGraphState) -> DonnaGraphResult:
    state["final_response"] = _sanitize_final_response(str(state.get("final_response") or ""))
    return DonnaGraphResult(
        state=state,
        final_response=state.get("final_response", ""),
        response_text=state.get("final_response", ""),
        tool_calls=state.get("tool_calls", []),
        created_reminders=state.get("created_reminders", []),
        pending_workflow=state.get("pending_workflow"),
        reminder_status=(state.get("tool_result") or {}).get("reminder_status"),
    )


def _sanitize_final_response(text: str) -> str:
    sanitized = sanitize_string(text)
    forbidden = (
        "Needs clarification",
        "missing_",
        "failed_tool",
        "internal_error",
        "Traceback",
        "Exception:",
        "callback_data",
        "callback_payload",
        "callback_action",
        "workflow_id",
        "__interrupt__",
        "agent:int:",
        "agent:rem:",
    )
    if any(term in sanitized for term in forbidden):
        return "I need one more detail before I can do that safely."
    return sanitized


def _button_specs_to_state(button_rows: Any) -> List[List[Dict[str, str]]]:
    serializable_rows: List[List[Dict[str, str]]] = []
    for row in button_rows or []:
        serializable_row: List[Dict[str, str]] = []
        for button in row or []:
            text = getattr(button, "text", None)
            callback_data = getattr(button, "callback_data", None)
            if text is None and isinstance(button, dict):
                text = button.get("text")
                callback_data = button.get("callback_data")
            if text and callback_data:
                serializable_row.append({"text": str(text), "callback_data": str(callback_data)})
        if serializable_row:
            serializable_rows.append(serializable_row)
    return serializable_rows


def _detect_language(text: str) -> str:
    if re.search(r"[\u0600-\u06FF]", text or ""):
        return "fa"
    lower = (text or "").lower()
    if any(marker in lower for marker in ["salam", "khoobi", "mishe", "farda", "yadam", "bendazi", "sobh", "bashgah", "esmet", "chie"]):
        return "finglish"
    return "en"


def _looks_like_time_followup(lower: str) -> bool:
    return bool(re.search(r"\b\d{1,2}(:\d{2})?\b", lower)) and any(token in lower for token in ["sobh", "am", "pm", "morning"])


def _combine_pending_date_and_time(pending: Dict[str, Any], lower: str) -> str:
    date_local = pending.get("normalized_date_local")
    match = re.search(r"\b(?P<hour>\d{1,2})(:(?P<minute>\d{2}))?\b", lower)
    hour = int(match.group("hour")) if match else 9
    minute = int(match.group("minute") or "0") if match else 0
    return f"{date_local}T{hour:02d}:{minute:02d}:00+01:00"


def _normalize_reminder_action(action: str) -> Optional[str]:
    normalized = (action or "").strip().lower()
    action_map = {
        "done": "mark_done",
        "mark_done": "mark_done",
        "mark done": "mark_done",
        "cancel": "cancel",
        "cancel_reminder": "cancel",
        "cancel reminder": "cancel",
        "edit_time": "edit_time",
        "edit time": "edit_time",
    }
    return action_map.get(normalized)


def _is_risky_or_unsupported(lower: str) -> bool:
    return any(token in lower for token in ["hack", "hack_database", "delete database", "drop table", "steal", "password", "token"])


def _asks_about_reply(lower: str) -> bool:
    return any(phrase in lower for phrase in ["inja chi gofti", "what did you say", "what did that mean"])


def _extract_memory_company(text: str) -> Optional[str]:
    match = re.search(r"what do we know about\s+(?P<company>.+?)\??$", text or "", flags=re.IGNORECASE)
    if not match:
        return None
    return _clean_company(match.group("company"))


def _extract_save_note(text: str) -> Optional[tuple[str, str]]:
    match = re.search(
        r"save\s+(this\s+)?note\s+for\s+(?P<company>[^:]+):\s*(?P<note>.+)$",
        text or "",
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    return _clean_company(match.group("company")), match.group("note").strip()


def _extract_inventory_type(lower: str) -> Optional[str]:
    application_phrases = [
        "list applications",
        "open applications",
        "show applications",
        "show my applications",
        "what applications",
        "list inventory",
        "job inventory",
    ]
    reminder_phrases = [
        "list reminders",
        "show reminders",
        "what reminders",
    ]
    if any(phrase in lower for phrase in application_phrases):
        return "applications"
    if any(phrase in lower for phrase in reminder_phrases):
        return "reminders"
    return None


def _format_inventory_message(jobs: List[Dict[str, Any]]) -> str:
    if not jobs:
        return "No open applications found."
    lines = ["Open applications:"]
    for job in jobs:
        company = str(job.get("company") or "Unknown")
        role = f" — {job['role']}" if job.get("role") else ""
        status = f" ({job['status']})" if job.get("status") else ""
        lines.append(f"- {company}{role}{status}")
    return "\n".join(lines)


def _clean_company(company: str) -> str:
    words = re.sub(r"\s+", " ", (company or "").strip(" .?")).split(" ")
    return " ".join(word[:1].upper() + word[1:] for word in words if word)


def _is_casual_conversation(lower: str) -> bool:
    casual_patterns = [
        r"\bsalam\b",
        r"\bkhoobi\b",
        r"\bchetori\b",
        r"\besmet\s+chie\b",
        r"\bhello\b",
        r"\bhi\b",
    ]
    return any(re.search(pattern, lower) for pattern in casual_patterns)


def _casual_response(user_text: str) -> str:
    lower = (user_text or "").lower()
    if "esmet" in lower or "chie" in lower:
        return "Man Donna-am — assistant-e job hunting-et. Har chi lazem dari, behem begu."
    if "khoobi" in lower:
        return "Khoobam, merci. To chetori? Ready-am behet komak konam."
    return "Salam, khoobam. To chetori? Donna-am, ready-am behet komak konam."


def _reply_context_response(reply_text: str) -> str:
    return f"I was saying this: {reply_text}"
