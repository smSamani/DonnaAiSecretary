import uuid
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories import (
    JobRepository, ContactRepository, ReminderRepository, 
    TimelineRepository, SemanticChunkRepository
)
from app.memory.context_resolver import ContextResolution

@dataclass
class ReadApplicationMemoryInput:
    user_id: str
    chat_id: str
    question: str
    target_company_hint: Optional[str] = None
    target_role_hint: Optional[str] = None
    resolved_context: Optional[ContextResolution] = None
    include_semantic: bool = False
    limit: int = 10

@dataclass
class ReadApplicationMemoryOutput:
    success: bool
    target_job_id: Optional[str] = None
    company_name: Optional[str] = None
    role_title: Optional[str] = None
    facts: Dict[str, Any] = field(default_factory=dict)
    contacts: List[Dict[str, Any]] = field(default_factory=list)
    open_reminders: List[Dict[str, Any]] = field(default_factory=list)
    recent_events: List[Dict[str, Any]] = field(default_factory=list)
    semantic_context: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

class ReadApplicationMemoryTool:
    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def execute(self, params: ReadApplicationMemoryInput) -> ReadApplicationMemoryOutput:
        async with self.session_maker() as session:
            async with session.begin():
                job_repo = JobRepository(session)
                contact_repo = ContactRepository(session)
                reminder_repo = ReminderRepository(session)
                chunk_repo = SemanticChunkRepository(session)
                timeline_repo = TimelineRepository(session)
                output = ReadApplicationMemoryOutput(success=False)
                company_to_search = params.target_company_hint
                
                if params.resolved_context and params.resolved_context.company:
                    company_to_search = params.resolved_context.company
                    
                if not company_to_search:
                    output.warnings.append("No target company identified. Needs clarification.")
                    return output
                    
                # 1. Lookup job
                jobs = await job_repo.find_by_company_name(company_to_search)
                if not jobs:
                    output.warnings.append(f"No job found for company: {company_to_search}")
                    return output
                    
                # For now, pick the most recent or matching role
                job = None
                if params.target_role_hint:
                    for j in jobs:
                        if j.role_title and params.target_role_hint.lower() in (j.role_title or "").lower():
                            job = j
                            break
                            
                if not job:
                    job = jobs[0] # Fallback to first
                    
                output.success = True
                output.target_job_id = str(job.id)
                output.company_name = job.company_name
                output.role_title = job.role_title
                
                output.facts = {
                    "status": job.status,
                    "location": job.location,
                    "work_mode": job.work_mode,
                    "applied_at": job.applied_at.isoformat() if job.applied_at else None,
                    "next_action": job.next_action,
                }
                
                # 2. Lookup Contacts
                contacts = await contact_repo.list_for_job(job.id)
                output.contacts = [
                    {"name": c.name, "role": c.role, "email": c.email, "phone": c.phone}
                    for c in contacts
                ]
                
                # 3. Lookup Open Reminders
                reminders = await reminder_repo.list_for_job(job.id)
                output.open_reminders = [
                    {"task": r.task, "reminder_at": r.reminder_at.isoformat(), "status": r.status}
                    for r in reminders if r.status == "pending"
                ]
                
                # 4. Lookup semantic chunks if requested
                if params.include_semantic:
                    # We don't have vector search yet, just list chunks up to limit
                    chunks = await chunk_repo.list_for_job(job.id)
                    output.semantic_context = [c.chunk_text for c in chunks[:params.limit]]
                    
        return output
