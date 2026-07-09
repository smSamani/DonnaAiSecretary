from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from app.ai.case_resolver import CaseResolver
from app.ai.extraction import ApplicationExtraction, ApplicationExtractor
from app.memory.context_resolver import ContextResolution
from app.tools.clear_reminders import ClearRemindersInput, ClearRemindersTool
from app.tools.close_case import CloseCaseInput, CloseCaseTool, DeleteCaseInput, DeleteCaseTool
from app.tools.create_reminder import CreateReminderInput, CreateReminderTool
from app.tools.list_inventory import (
    ListOpenApplicationsInput,
    ListOpenApplicationsTool,
    ListRemindersInput,
    ListRemindersTool,
)
from app.tools.read_application_memory import ReadApplicationMemoryInput, ReadApplicationMemoryTool
from app.tools.reminder_actions import ReminderActionInput, ReminderActionTool
from app.tools.save_application_note import SaveApplicationNoteInput, SaveApplicationNoteTool
from app.tools.update_case import UpdateCaseInput, UpdateCaseTool


class ReadMemoryArgs(BaseModel):
    company: str = Field(description="Company name to read from saved application memory.")
    question: str = Field(default="What do we know?", description="User's memory question.")


class ListInventoryArgs(BaseModel):
    kind: Literal["applications", "reminders"] = "applications"
    limit: int = Field(default=10, ge=1, le=25)


class ResolveCaseArgs(BaseModel):
    message: str = Field(description="The user message to resolve to an existing case.")
    explicit_company: Optional[str] = None
    reply_company: Optional[str] = None
    active_job_id: Optional[str] = None


class ExtractApplicationArgs(BaseModel):
    text: str = Field(description="Raw job/application/follow-up text to extract.")


class SaveApplicationArgs(BaseModel):
    raw_text: str
    company_name: str
    role_title: Optional[str] = None
    status: Optional[str] = None
    location: Optional[str] = None
    work_mode: Optional[str] = None
    summary: Optional[str] = None
    next_action: Optional[str] = None
    next_action_at_local: Optional[str] = None


class UpdateCaseArgs(BaseModel):
    job_id: str
    event_type: Literal["follow_up_email", "phone_call", "interview", "note", "status_change"]
    summary: str
    content: Optional[str] = None
    job_field_updates: Dict[str, Any] = Field(default_factory=dict)


class CreateReminderArgs(BaseModel):
    task: str
    when_local: str = Field(description="Natural time text or ISO datetime.")
    job_id: Optional[str] = None
    source_summary: Optional[str] = None


class ReminderActionArgs(BaseModel):
    reminder_id: str
    action: Literal["mark_done", "cancel", "edit_time", "view_context", "delete"]


class ClearRemindersArgs(BaseModel):
    confirm_all: bool = Field(
        default=True,
        description="Delete ALL of the user's pending reminders in one operation.",
    )


class CloseCaseArgs(BaseModel):
    job_id: str
    status: str = "closed"


class DeleteCaseArgs(BaseModel):
    job_id: str


@dataclass(frozen=True)
class AgentToolSpec:
    name: str
    description: str
    args_schema: type[BaseModel]
    requires_approval: bool = False
    destructive: bool = False

    def to_langchain_tool(self) -> StructuredTool:
        async def _schema_only_tool(**kwargs):
            return "Tool execution is handled by Donna's approved tool node."

        return StructuredTool.from_function(
            coroutine=_schema_only_tool,
            name=self.name,
            description=self.description,
            args_schema=self.args_schema,
        )


AGENT_TOOL_SPECS: List[AgentToolSpec] = [
    AgentToolSpec("read_memory", "Read saved application memory for a company.", ReadMemoryArgs),
    AgentToolSpec("list_inventory", "List open applications or pending reminders.", ListInventoryArgs),
    AgentToolSpec("resolve_case", "Resolve a user message to the correct saved job case.", ResolveCaseArgs),
    AgentToolSpec("extract_application", "Extract structured job application data from text.", ExtractApplicationArgs),
    AgentToolSpec("save_application", "Save a new application or application note.", SaveApplicationArgs, True),
    AgentToolSpec("update_case", "Log an event and update fields on an existing job case.", UpdateCaseArgs, True),
    AgentToolSpec("create_reminder", "Create a reminder for the user.", CreateReminderArgs, True),
    AgentToolSpec("reminder_action", "Act on ONE specific reminder by its id (mark done, cancel, edit time, delete).", ReminderActionArgs, True),
    AgentToolSpec("clear_reminders", "Delete ALL of the user's pending reminders at once. Use this for 'delete/clear all my reminders' instead of deleting them one by one.", ClearRemindersArgs, True, True),
    AgentToolSpec("close_case", "Close an existing job case.", CloseCaseArgs, True),
    AgentToolSpec("delete_case", "Permanently delete an existing job case.", DeleteCaseArgs, True, True),
]


def build_langchain_tools() -> List[StructuredTool]:
    return [spec.to_langchain_tool() for spec in AGENT_TOOL_SPECS]


def tool_spec_by_name() -> Dict[str, AgentToolSpec]:
    return {spec.name: spec for spec in AGENT_TOOL_SPECS}


class AgentToolExecutor:
    def __init__(self, session_factory, config, extractor=None, resolver=None):
        self.session_factory = session_factory
        self.config = config
        self.extractor = extractor or ApplicationExtractor(config=config)
        self.resolver = resolver or CaseResolver(session_factory, config) if session_factory else None

    async def execute(self, name: str, args: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        if name == "read_memory":
            return await self._read_memory(args, context)
        if name == "list_inventory":
            return await self._list_inventory(args, context)
        if name == "resolve_case":
            return await self._resolve_case(args, context)
        if name == "extract_application":
            return await self._extract_application(args, context)
        if name == "save_application":
            return await self._save_application(args, context)
        if name == "update_case":
            return await self._update_case(args, context)
        if name == "create_reminder":
            return await self._create_reminder(args, context)
        if name == "reminder_action":
            return await self._reminder_action(args, context)
        if name == "clear_reminders":
            return await self._clear_reminders(args, context)
        if name == "close_case":
            return await self._close_case(args, context)
        if name == "delete_case":
            return await self._delete_case(args, context)
        return {"success": False, "message": "That tool is not available."}

    async def _read_memory(self, args, context):
        output = await ReadApplicationMemoryTool(self.session_factory).execute(
            ReadApplicationMemoryInput(
                user_id=context["user_id"],
                chat_id=context["chat_id"],
                question=str(args.get("question") or context.get("user_text") or ""),
                target_company_hint=str(args.get("company") or ""),
                include_semantic=True,
            )
        )
        return _dataclass_to_json(output)

    async def _list_inventory(self, args, context):
        kind = str(args.get("kind") or "applications")
        if kind == "reminders":
            output = await ListRemindersTool(self.session_factory).execute(
                ListRemindersInput(user_id=context["user_id"], limit=int(args.get("limit") or 10))
            )
        else:
            output = await ListOpenApplicationsTool(self.session_factory).execute(
                ListOpenApplicationsInput(user_id=context["user_id"], limit=int(args.get("limit") or 10))
            )
        return _dataclass_to_json(output)

    async def _resolve_case(self, args, context):
        if not self.resolver:
            return {"success": False, "needs_clarification": True, "message": "No case resolver available."}
        result = await self.resolver.resolve(
            message_text=str(args.get("message") or context.get("user_text") or ""),
            explicit_company=args.get("explicit_company"),
            reply_company=args.get("reply_company") or context.get("reply_company"),
            active_job_id=args.get("active_job_id") or context.get("active_job_id"),
        )
        return {"success": bool(result.job_id), **_dataclass_to_json(result)}

    async def _extract_application(self, args, context):
        extraction = await self.extractor.extract(
            str(args.get("text") or context.get("user_text") or ""),
            timezone=str(context.get("timezone") or "Europe/London"),
        )
        return {"success": True, "extraction": _dataclass_to_json(extraction)}

    async def _save_application(self, args, context):
        extraction = ApplicationExtraction(
            is_job_application=True,
            company_name=args.get("company_name"),
            role_title=args.get("role_title"),
            status=args.get("status"),
            location=args.get("location"),
            work_mode=args.get("work_mode"),
            summary=args.get("summary"),
            next_action=args.get("next_action"),
            next_action_at_local=args.get("next_action_at_local"),
            confidence=1.0,
        )
        output = await SaveApplicationNoteTool(self.session_factory).execute(
            SaveApplicationNoteInput(
                user_id=context["user_id"],
                chat_id=context["chat_id"],
                message_id=context["message_id"],
                raw_text=str(args.get("raw_text") or context.get("user_text") or ""),
                extraction=extraction,
                resolved_context=ContextResolution(company=args.get("company_name"), source="agent"),
            )
        )
        result = _dataclass_to_json(output)
        if args.get("next_action"):
            result["next_action"] = args.get("next_action")
        if args.get("next_action_at_local"):
            result["next_action_at_local"] = args.get("next_action_at_local")
        return result

    async def _update_case(self, args, context):
        updates = dict(args.get("job_field_updates") or {})
        if isinstance(updates.get("next_action_at"), str):
            try:
                updates["next_action_at"] = datetime.fromisoformat(updates["next_action_at"])
            except ValueError:
                pass
        output = await UpdateCaseTool(self.session_factory).execute(
            UpdateCaseInput(
                user_id=context["user_id"],
                chat_id=context["chat_id"],
                message_id=context["message_id"],
                job_id=str(args.get("job_id") or ""),
                event_type=str(args.get("event_type") or "note"),
                summary=str(args.get("summary") or "Updated case."),
                content=args.get("content"),
                job_field_updates=updates,
            )
        )
        result = _dataclass_to_json(output)
        next_action = updates.get("next_action") or args.get("next_action")
        next_action_at = (
            updates.get("next_action_at_local")
            or updates.get("next_action_at")
            or args.get("next_action_at_local")
        )
        if next_action:
            result["next_action"] = next_action
        if next_action_at:
            result["next_action_at_local"] = next_action_at
        return result

    async def _create_reminder(self, args, context):
        target_job_id = args.get("job_id")
        if target_job_id:
            try:
                target_job_id = uuid.UUID(str(target_job_id))
            except (TypeError, ValueError):
                target_job_id = args.get("job_id")
        tz_name = str(context.get("timezone") or "Europe/London")
        time_text = _normalize_when_local_to_utc_iso(args.get("when_local"), tz_name)
        output = await CreateReminderTool(self.session_factory).execute(
            CreateReminderInput(
                user_id=context["user_id"],
                chat_id=context["chat_id"],
                message_id=context["message_id"],
                task=str(args.get("task") or "Reminder"),
                time_text=str(time_text or ""),
                target_job_id=target_job_id,
                source_summary=args.get("source_summary"),
                timezone=tz_name,
            )
        )
        return _dataclass_to_json(output)

    async def _reminder_action(self, args, context):
        output = await ReminderActionTool(self.session_factory).execute(
            ReminderActionInput(
                user_id=context["user_id"],
                chat_id=context["chat_id"],
                message_id=context["message_id"],
                action_type=str(args.get("action") or "view_context"),
                callback_reminder_id=str(args.get("reminder_id") or ""),
            )
        )
        return _dataclass_to_json(output)

    async def _clear_reminders(self, args, context):
        output = await ClearRemindersTool(self.session_factory).execute(
            ClearRemindersInput(
                user_id=context["user_id"],
                chat_id=context["chat_id"],
                message_id=context["message_id"],
            )
        )
        return _dataclass_to_json(output)

    async def _close_case(self, args, context):
        output = await CloseCaseTool(self.session_factory).execute(
            CloseCaseInput(
                user_id=context["user_id"],
                chat_id=context["chat_id"],
                message_id=context["message_id"],
                job_id=str(args.get("job_id") or ""),
                status=str(args.get("status") or "closed"),
            )
        )
        return _dataclass_to_json(output)

    async def _delete_case(self, args, context):
        output = await DeleteCaseTool(self.session_factory).execute(
            DeleteCaseInput(
                user_id=context["user_id"],
                chat_id=context["chat_id"],
                message_id=context["message_id"],
                job_id=str(args.get("job_id") or ""),
            )
        )
        return _dataclass_to_json(output)


def _normalize_when_local_to_utc_iso(when_local, tz_name: str):
    """Interpret an LLM-provided local datetime as tz_name and return a UTC ISO string.

    The agent is told to output `when_local` as a LOCAL ISO datetime (e.g. 2026-07-09T22:27:00);
    a naive value is treated as local time in tz_name and converted to UTC so it is stored correctly.
    Non-ISO / natural text is returned unchanged for the downstream parser to try.
    """
    from datetime import timezone as _tz
    from zoneinfo import ZoneInfo

    if not when_local:
        return when_local
    try:
        dt = datetime.fromisoformat(str(when_local))
    except (ValueError, TypeError):
        return when_local
    if dt.tzinfo is None:
        try:
            dt = dt.replace(tzinfo=ZoneInfo(tz_name))
        except Exception:
            dt = dt.replace(tzinfo=_tz.utc)
    return dt.astimezone(_tz.utc).isoformat()


def _dataclass_to_json(value: Any) -> Dict[str, Any]:
    if hasattr(value, "model_dump"):
        return _json_safe(value.model_dump())
    if hasattr(value, "__dict__"):
        return _json_safe(dict(value.__dict__))
    if isinstance(value, dict):
        return _json_safe(value)
    return {"value": _json_safe(value)}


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
