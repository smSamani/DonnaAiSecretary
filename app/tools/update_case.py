import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.agent.result import SAFE_AGENT_FAILURE_TEXT
from app.db.repositories import (
    ActionHistoryRepository,
    JobEventRepository,
    JobRepository,
    SemanticChunkRepository,
)
from app.memory.action_history import ActionHistoryService
from app.memory.idempotency import build_idempotency_key
from app.utils.sanitization import sanitize_string


ALLOWED_JOB_FIELD_UPDATES = {
    "status",
    "location",
    "work_mode",
    "next_action",
    "next_action_at",
    "last_contacted_at",
    "contact_name",
    "contact_email",
    "contact_phone",
    "summary",
}


@dataclass
class UpdateCaseInput:
    user_id: str
    chat_id: str
    message_id: str
    job_id: str
    event_type: str
    summary: str
    content: Optional[str] = None
    job_field_updates: Dict[str, Any] = field(default_factory=dict)


@dataclass
class UpdateCaseOutput:
    success: bool
    job_id: Optional[str] = None
    event_id: Optional[str] = None
    action_history_id: Optional[str] = None
    applied_updates: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


class UpdateCaseTool:
    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def execute(self, params: UpdateCaseInput) -> UpdateCaseOutput:
        output = UpdateCaseOutput(success=False)
        failed_action_id = None
        failure_summary = None

        try:
            try:
                job_uuid = uuid.UUID(params.job_id)
            except (TypeError, ValueError):
                output.warnings.append("Invalid job ID format.")
                return output

            async with self.session_maker() as session:
                async with session.begin():
                    job_repo = JobRepository(session)
                    event_repo = JobEventRepository(session)
                    chunk_repo = SemanticChunkRepository(session)
                    action_service = ActionHistoryService(ActionHistoryRepository(session))

                    idem_key = build_idempotency_key(
                        action_type="update_case",
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        message_id=params.message_id,
                        target_id=params.job_id,
                    )

                    dup = await action_service.check_duplicate(idem_key)
                    if dup and dup.status == "succeeded":
                        output.success = True
                        output.job_id = str(dup.target_id) if dup.target_id else params.job_id
                        output.action_history_id = str(dup.id)
                        after = dup.after_snapshot or {}
                        output.event_id = after.get("event_id")
                        output.applied_updates = after.get("applied_updates", {})
                        output.warnings.append("Skipped duplicate update.")
                        return output

                    job = await job_repo.get_job(job_uuid)
                    if job is None:
                        output.warnings.append("Case not found.")
                        return output

                    before_snapshot = {
                        "job_id": str(job.id),
                        "company_name": job.company_name,
                        "role_title": job.role_title,
                        "status": job.status,
                    }
                    action = await action_service.start_action(
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        action_type="update_case",
                        idempotency_key=idem_key,
                        target_type="job",
                        target_id=params.job_id,
                        before_snapshot=before_snapshot,
                    )
                    failed_action_id = action.id

                    try:
                        event = await event_repo.create_event(
                            job_id=job_uuid,
                            event_type=params.event_type,
                            summary=params.summary,
                            content=params.content,
                        )

                        requested_updates = params.job_field_updates or {}
                        unknown_fields = sorted(set(requested_updates) - ALLOWED_JOB_FIELD_UPDATES)
                        for key in unknown_fields:
                            output.warnings.append(f"Ignored unsupported job field: {key}")

                        allowed_updates = {
                            key: value
                            for key, value in requested_updates.items()
                            if key in ALLOWED_JOB_FIELD_UPDATES
                        }
                        if allowed_updates:
                            await job_repo.update_job(job_uuid, **allowed_updates)
                            output.applied_updates = dict(allowed_updates)

                        if params.content:
                            await chunk_repo.create_chunk(
                                job_id=job_uuid,
                                chunk_text=params.content,
                                event_id=event.id,
                            )

                        after_snapshot = {
                            "job_id": str(job_uuid),
                            "event_id": str(event.id),
                            "applied_updates": _json_safe(output.applied_updates),
                        }
                        await action_service.mark_success(action.id, after_snapshot=after_snapshot)

                        output.success = True
                        output.job_id = str(job_uuid)
                        output.event_id = str(event.id)
                        output.action_history_id = str(action.id)
                        return output
                    except Exception as exc:
                        failure_summary = sanitize_string(str(exc))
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


def _json_safe(value):
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value
