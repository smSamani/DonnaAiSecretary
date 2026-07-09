import uuid
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories import (
    ReminderRepository, ActionHistoryRepository, JobRepository
)
from app.memory.action_history import ActionHistoryService
from app.memory.idempotency import build_idempotency_key
from app.agent.result import SAFE_AGENT_FAILURE_TEXT
from app.utils.sanitization import sanitize_string

@dataclass
class ReminderActionInput:
    user_id: str
    chat_id: str
    message_id: str
    action_type: str # mark_done, cancel, edit_time, view_context, delete
    callback_reminder_id: Optional[str] = None
    reply_reminder_id: Optional[str] = None
    new_time_utc: Optional[datetime] = None

@dataclass
class ReminderActionOutput:
    success: bool
    needs_user_input: bool = False
    clarification_options: List[str] = field(default_factory=list)
    reminder_id: Optional[str] = None
    action_performed: Optional[str] = None
    context_data: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

class ReminderActionTool:
    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def execute(self, params: ReminderActionInput) -> ReminderActionOutput:
        output = ReminderActionOutput(success=False)
        failed_action_id = None
        failure_summary = None
        try:
            async with self.session_maker() as session:
                async with session.begin():
                    reminder_repo = ReminderRepository(session)
                    job_repo = JobRepository(session)
                    action_service = ActionHistoryService(ActionHistoryRepository(session))

                    target_id = params.callback_reminder_id or params.reply_reminder_id

                    if not target_id:
                        output.needs_user_input = True
                        output.warnings.append("No reminder ID provided.")
                        return output

                    try:
                        target_uuid = uuid.UUID(target_id)
                    except ValueError:
                        output.warnings.append("Invalid reminder ID format.")
                        return output

                    # Idempotency
                    idem_key = build_idempotency_key(
                        action_type=f"reminder_{params.action_type}",
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        message_id=params.message_id,
                        target_id=target_id
                    )

                    dup = await action_service.check_duplicate(idem_key)
                    if dup and dup.status == "succeeded":
                        output.success = True
                        output.action_performed = params.action_type
                        output.warnings.append("Skipped duplicate action.")
                        return output

                    rem = await reminder_repo.get_reminder(target_uuid)
                    if not rem:
                        if params.action_type == "delete":
                            action = await action_service.start_action(
                                user_id=params.user_id,
                                chat_id=params.chat_id,
                                action_type="reminder_delete",
                                idempotency_key=idem_key,
                                target_type="reminder",
                                target_id=target_id,
                            )
                            await action_service.mark_success(
                                action.id,
                                after_snapshot={"deleted": False},
                            )
                            output.success = True
                            output.reminder_id = target_id
                            output.action_performed = "delete"
                            output.warnings.append("Reminder already deleted.")
                            return output
                        output.warnings.append("Reminder not found.")
                        return output

                    output.reminder_id = str(rem.id)

                    if params.action_type == "view_context":
                        # No writes, no idempotency needed really
                        output.success = True
                        output.action_performed = "view_context"
                        output.context_data = {
                            "task": rem.task,
                            "status": rem.status,
                            "reminder_at": rem.reminder_at.isoformat() if rem.reminder_at else None,
                            "job_id": str(rem.job_id) if rem.job_id else None
                        }
                        return output

                    action = await action_service.start_action(
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        action_type=f"reminder_{params.action_type}",
                        idempotency_key=idem_key,
                        target_type="reminder",
                        target_id=target_id,
                        before_snapshot={"status": rem.status}
                    )
                    failed_action_id = action.id

                    try:
                        if params.action_type == "mark_done":
                            if rem.status != "done":
                                await reminder_repo.mark_done(rem.id, datetime.now(timezone.utc))
                            output.action_performed = "mark_done"

                        elif params.action_type == "cancel":
                            if rem.status != "cancelled":
                                await reminder_repo.cancel_reminder(rem.id, datetime.now(timezone.utc))
                            output.action_performed = "cancel"

                        elif params.action_type == "edit_time":
                            if params.new_time_utc:
                                rem.reminder_at = params.new_time_utc
                                session.add(rem)
                                await session.flush()
                            output.action_performed = "edit_time"

                        elif params.action_type == "delete":
                            await reminder_repo.delete_reminder(rem.id)
                            output.action_performed = "delete"

                        else:
                            output.warnings.append(f"Unknown action type: {params.action_type}")
                            return output

                        after_snapshot = {"status": rem.status}
                        if params.action_type == "delete":
                            after_snapshot = {"deleted": True}
                        await action_service.mark_success(action.id, after_snapshot=after_snapshot)
                        output.success = True
                        return output

                    except Exception as e:
                        failure_summary = sanitize_string(str(e))
                        output.warnings.append(SAFE_AGENT_FAILURE_TEXT)
                        raise
        except Exception:
            if failed_action_id and failure_summary:
                async with self.session_maker() as session:
                    async with session.begin():
                        await ActionHistoryService(ActionHistoryRepository(session)).mark_failure(
                            failed_action_id,
                            failure_summary,
                        )
            return output
