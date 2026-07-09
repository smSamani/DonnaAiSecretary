import uuid
from dataclasses import dataclass, field
from typing import List, Optional

from app.agent.result import SAFE_AGENT_FAILURE_TEXT
from app.db.repositories import ActionHistoryRepository, JobEventRepository, JobRepository
from app.memory.action_history import ActionHistoryService
from app.memory.idempotency import build_idempotency_key
from app.utils.sanitization import sanitize_string


@dataclass
class CloseCaseInput:
    user_id: str
    chat_id: str
    message_id: str
    job_id: str
    status: str = "closed"


@dataclass
class CloseCaseOutput:
    success: bool
    job_id: Optional[str] = None
    action_history_id: Optional[str] = None
    event_id: Optional[str] = None
    warnings: List[str] = field(default_factory=list)


@dataclass
class DeleteCaseInput:
    user_id: str
    chat_id: str
    message_id: str
    job_id: str


@dataclass
class DeleteCaseOutput:
    success: bool
    job_id: Optional[str] = None
    action_history_id: Optional[str] = None
    deleted: bool = False
    warnings: List[str] = field(default_factory=list)


class CloseCaseTool:
    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def execute(self, params: CloseCaseInput) -> CloseCaseOutput:
        output = CloseCaseOutput(success=False)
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
                    action_service = ActionHistoryService(ActionHistoryRepository(session))

                    idem_key = build_idempotency_key(
                        action_type="close_case",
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
                        output.warnings.append("Skipped duplicate close.")
                        return output

                    job = await job_repo.get_job(job_uuid)
                    if job is None:
                        output.warnings.append("Case not found.")
                        return output

                    action = await action_service.start_action(
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        action_type="close_case",
                        idempotency_key=idem_key,
                        target_type="job",
                        target_id=params.job_id,
                        before_snapshot={
                            "company_name": job.company_name,
                            "role_title": job.role_title,
                            "status": job.status,
                        },
                    )
                    failed_action_id = action.id

                    try:
                        closed_job = await job_repo.close_job(job_uuid, params.status)
                        if closed_job is None:
                            output.warnings.append("Case not found.")
                            return output

                        event = await event_repo.create_event(
                            job_id=job_uuid,
                            event_type="status_change",
                            summary=f"Case closed ({params.status})",
                        )
                        after_snapshot = {
                            "job_id": str(job_uuid),
                            "status": params.status,
                            "event_id": str(event.id),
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


class DeleteCaseTool:
    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def execute(self, params: DeleteCaseInput) -> DeleteCaseOutput:
        output = DeleteCaseOutput(success=False, job_id=params.job_id)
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
                    action_service = ActionHistoryService(ActionHistoryRepository(session))

                    idem_key = build_idempotency_key(
                        action_type="delete_case",
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        message_id=params.message_id,
                        target_id=params.job_id,
                    )
                    dup = await action_service.check_duplicate(idem_key)
                    if dup and dup.status == "succeeded":
                        output.success = True
                        output.action_history_id = str(dup.id)
                        output.deleted = bool((dup.after_snapshot or {}).get("deleted"))
                        output.warnings.append("Skipped duplicate delete.")
                        return output

                    job = await job_repo.get_job(job_uuid)
                    before_snapshot = None
                    if job is not None:
                        before_snapshot = {
                            "company_name": job.company_name,
                            "role_title": job.role_title,
                            "status": job.status,
                        }

                    action = await action_service.start_action(
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        action_type="delete_case",
                        idempotency_key=idem_key,
                        target_type="job",
                        target_id=params.job_id,
                        before_snapshot=before_snapshot,
                    )
                    failed_action_id = action.id

                    try:
                        deleted = await job_repo.delete_job(job_uuid)
                        if not deleted:
                            output.warnings.append("Case already deleted.")

                        await action_service.mark_success(
                            action.id,
                            after_snapshot={"job_id": params.job_id, "deleted": deleted},
                        )

                        output.success = True
                        output.deleted = deleted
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
