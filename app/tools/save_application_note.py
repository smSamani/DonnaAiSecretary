import uuid
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories import (
    JobRepository, ContactRepository, TimelineRepository, 
    ActionHistoryRepository, RawInputRepository, SemanticChunkRepository,
    JobEventRepository
)
from app.memory.action_history import ActionHistoryService
from app.memory.idempotency import build_idempotency_key
from app.memory.context_resolver import ContextResolver, ContextResolution
from app.ai.extraction import ApplicationExtraction
from app.agent.result import SAFE_AGENT_FAILURE_TEXT
from app.utils.sanitization import sanitize_string

@dataclass
class SaveApplicationNoteInput:
    user_id: str
    chat_id: str
    message_id: str
    raw_text: str
    extraction: ApplicationExtraction
    resolved_context: ContextResolution

@dataclass
class SaveApplicationNoteOutput:
    success: bool
    job_id: Optional[str] = None
    action_history_id: Optional[str] = None
    needs_user_input: bool = False
    clarification_options: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

class SaveApplicationNoteTool:
    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def execute(self, params: SaveApplicationNoteInput) -> SaveApplicationNoteOutput:
        output = SaveApplicationNoteOutput(success=False)
        failed_action_id = None
        failure_summary = None
        try:
            async with self.session_maker() as session:
                async with session.begin():
                    job_repo = JobRepository(session)
                    contact_repo = ContactRepository(session)
                    job_event_repo = JobEventRepository(session)
                    raw_repo = RawInputRepository(session)
                    chunk_repo = SemanticChunkRepository(session)
                    action_service = ActionHistoryService(ActionHistoryRepository(session))

                    # 1. Ambiguity Check
                    if params.resolved_context.needs_clarification and not params.extraction.company_name:
                        output.needs_user_input = True
                        output.clarification_options = ["Company Name"]
                        return output

                    target_company = params.extraction.company_name
                    if params.resolved_context.company and not target_company:
                        # Active context is fallback
                        target_company = params.resolved_context.company

                    if not target_company:
                        output.needs_user_input = True
                        output.clarification_options = ["Company Name"]
                        return output

                    # 2. Idempotency Check
                    idem_key = build_idempotency_key(
                        action_type="save_application_note",
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        message_id=params.message_id
                    )

                    dup = await action_service.check_duplicate(idem_key)
                    if dup and dup.status == "succeeded":
                        output.success = True
                        output.action_history_id = str(dup.id)
                        output.job_id = str(dup.target_id)
                        output.warnings.append("Skipped duplicate save.")
                        return output

                    # 3. Start Action
                    action = await action_service.start_action(
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        action_type="save_application_note",
                        idempotency_key=idem_key
                    )
                    failed_action_id = action.id

                    try:
                        # 4. Create or update Jobs
                        job_list = await job_repo.find_by_company_name(target_company)
                        job = None
                        if job_list:
                            job = job_list[0]
                        else:
                            job = await job_repo.create_job(
                                company_name=target_company,
                                role_title=params.extraction.role_title
                            )
                            
                        # Update fields if extraction has them
                        update_data = {}
                        if params.extraction.status: update_data["status"] = params.extraction.status
                        if params.extraction.location: update_data["location"] = params.extraction.location
                        if params.extraction.work_mode: update_data["work_mode"] = params.extraction.work_mode
                        if params.extraction.next_action: update_data["next_action"] = params.extraction.next_action
                        
                        if update_data:
                            await job_repo.update_job(job.id, **update_data)
                            
                        # 5. Contacts
                        if params.extraction.contact_name:
                            await contact_repo.create_contact(
                                job_id=job.id,
                                name=params.extraction.contact_name,
                                role=params.extraction.contact_role,
                                email=params.extraction.contact_email,
                                phone=params.extraction.contact_phone
                            )
                            
                        # 6. Raw Inputs
                        await raw_repo.create_raw_input(
                            user_id=params.user_id,
                            chat_id=params.chat_id,
                            message_id=params.message_id,
                            input_type="text",
                            content=params.raw_text,
                            source_metadata={
                                "platform": "telegram",
                                "extraction": str(params.extraction.__dict__)
                            }
                        )
                        
                        # 7. Job Events (Timeline)
                        await job_event_repo.create_event(
                            job_id=job.id,
                            event_type="application_saved",
                            summary=f"Saved application note for {params.extraction.role_title} at {params.extraction.company_name}",
                            content=params.raw_text
                        )
                        
                        # 8. Semantic Chunks
                        if params.extraction.user_strengths or params.extraction.user_gaps:
                            chunk_text = f"Strengths: {params.extraction.user_strengths}. Gaps: {params.extraction.user_gaps}"
                            await chunk_repo.create_chunk(job_id=job.id, chunk_text=chunk_text)
                            
                        # 9. Mark Success
                        await action_service.mark_success(action.id, after_snapshot={"job_id": str(job.id)})
                        
                        output.success = True
                        output.job_id = str(job.id)
                        output.action_history_id = str(action.id)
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
