import uuid
from typing import Optional, List
from dataclasses import dataclass, field
from datetime import datetime, timezone
import dateutil.tz

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories import (
    ReminderRepository, JobRepository, ActionHistoryRepository
)
from app.memory.action_history import ActionHistoryService
from app.memory.idempotency import build_idempotency_key
from app.agent.result import SAFE_AGENT_FAILURE_TEXT
from app.utils.sanitization import sanitize_string
from app.utils.dates import parse_explicit_time

@dataclass
class ReminderExtraction:
    task: str
    reminder_time_str: Optional[str] = None
    
    @property
    def reminder_time(self) -> Optional[datetime]:
        if not self.reminder_time_str:
            return None
        try:
            dt = datetime.fromisoformat(self.reminder_time_str)
            if not dt.tzinfo:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            return None

@dataclass
class CreateReminderInput:
    user_id: str
    chat_id: str
    message_id: str
    task: str
    time_text: Optional[str] = None
    target_company_hint: Optional[str] = None
    target_job_id: Optional[str] = None
    reply_context: Optional[str] = None
    source_summary: Optional[str] = None
    timezone: str = "Europe/London"

@dataclass
class CreateReminderOutput:
    success: bool
    needs_user_input: bool = False
    interrupt_type: Optional[str] = None
    reminder_id: Optional[str] = None
    job_id: Optional[str] = None
    task: str = ""
    reminder_at_utc: Optional[str] = None
    display_time: Optional[str] = None
    warnings: List[str] = field(default_factory=list)

class CreateReminderTool:
    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def execute(self, params: CreateReminderInput) -> CreateReminderOutput:
        output = CreateReminderOutput(success=False, task=params.task)
        failed_action_id = None
        failure_summary = None
        try:
            async with self.session_maker() as session:
                async with session.begin():
                    reminder_repo = ReminderRepository(session)
                    job_repo = JobRepository(session)
                    action_service = ActionHistoryService(ActionHistoryRepository(session))

                    # 1. Parse time
                    dt_utc = None
                    if params.time_text:
                        dt_utc = parse_explicit_time(params.time_text)

                    if not dt_utc:
                        output.needs_user_input = True
                        output.interrupt_type = "missing_reminder_time"
                        output.warnings.append("Could not parse reminder time.")
                        return output

                    if not dt_utc.tzinfo:
                        dt_utc = dt_utc.replace(tzinfo=timezone.utc)

                    # 2. Idempotency Check
                    idem_key = build_idempotency_key(
                        action_type="create_reminder",
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        message_id=params.message_id
                    )

                    dup = await action_service.check_duplicate(idem_key)
                    if dup and dup.status == "succeeded":
                        output.success = True
                        
                        target_id = dup.target_id
                        if not target_id and dup.after_snapshot:
                            target_id = dup.after_snapshot.get("reminder_id")
                            
                        if target_id:
                            output.reminder_id = str(target_id)
                            rem = await reminder_repo.get_reminder(uuid.UUID(target_id))
                            if rem:
                                output.task = rem.task
                                tz = dateutil.tz.gettz(params.timezone) or timezone.utc
                                reminder_at = rem.reminder_at
                                if reminder_at.tzinfo is None:
                                    reminder_at = reminder_at.replace(tzinfo=tz)
                                output.reminder_at_utc = reminder_at.isoformat()
                                local_dt = reminder_at.astimezone(tz)
                                output.display_time = local_dt.strftime("%Y-%m-%d %H:%M %Z")
                                
                        output.warnings.append("Skipped duplicate reminder.")
                        return output

                    # 3. Resolve target job
                    job_id = None
                    if params.target_job_id:
                        job_id = params.target_job_id
                    elif params.target_company_hint:
                        jobs = await job_repo.find_by_company_name(params.target_company_hint)
                        if jobs:
                            job_id = jobs[0].id

                    # 4. Start action
                    action = await action_service.start_action(
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        action_type="create_reminder",
                        idempotency_key=idem_key
                    )
                    failed_action_id = action.id

                    try:
                        # 5. Create reminder
                        # Persist chat_id/user_id so the proactive delivery worker can send
                        # to the right chat (see ReminderDeliveryWorker chat resolution).
                        rem = await reminder_repo.create_reminder(
                            task=params.task,
                            reminder_at=dt_utc,
                            job_id=job_id,
                            source_message_id=params.message_id,
                            source_summary=params.source_summary,
                            metadata_json={
                                "user_id": params.user_id,
                                "chat_id": params.chat_id,
                            },
                        )

                        # 6. Mark Success
                        await action_service.mark_success(action.id, after_snapshot={"reminder_id": str(rem.id)})

                        output.success = True
                        output.reminder_id = str(rem.id)
                        output.job_id = str(job_id) if job_id else None
                        output.reminder_at_utc = dt_utc.isoformat()

                        # Formatting display time
                        tz = dateutil.tz.gettz(params.timezone) or timezone.utc
                        local_dt = dt_utc.astimezone(tz)
                        output.display_time = local_dt.strftime("%Y-%m-%d %H:%M %Z")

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
