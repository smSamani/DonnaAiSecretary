from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.db.repositories import JobRepository, ReminderRepository, ContactRepository
from app.db.models import Job, Reminder


def _friendly_reminder_time(dt, tz_name: str = "Europe/London") -> str:
    """UTC-stored reminder time -> a short, readable local string (Today/Tomorrow/weekday)."""
    if not dt:
        return "no time set"
    try:
        tz = ZoneInfo(tz_name)
        aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        local = aware.astimezone(tz)
        today = datetime.now(tz).date()
        delta = (local.date() - today).days
        if delta == 0:
            day = "Today"
        elif delta == 1:
            day = "Tomorrow"
        elif delta == -1:
            day = "Yesterday"
        elif 1 < delta < 7:
            day = local.strftime("%A")
        else:
            day = local.strftime("%a %d %b")
        return f"{day} at {local.strftime('%H:%M')}"
    except Exception:
        return str(dt)

@dataclass
class ListOpenApplicationsInput:
    user_id: str
    status_filter: Optional[str] = None
    company_filter: Optional[str] = None
    limit: int = 10
    include_next_action: bool = True
    include_contact: bool = True

@dataclass
class ListOpenApplicationsOutput:
    success: bool
    jobs: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

class ListOpenApplicationsTool:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def execute(self, params: ListOpenApplicationsInput) -> ListOpenApplicationsOutput:
        async with self.session_factory() as session:
            async with session.begin():
                job_repo = JobRepository(session)
                contact_repo = ContactRepository(session)
                
                output = ListOpenApplicationsOutput(success=False)
                
                jobs = await job_repo.list_open_jobs()
                
                filtered = []
                for j in jobs:
                    if params.status_filter and j.status != params.status_filter:
                        continue
                    if params.company_filter and params.company_filter.lower() not in j.company_name.lower():
                        continue
                    filtered.append(j)
                    
                filtered = filtered[:params.limit]
                
                for j in filtered:
                    job_data = {
                        "id": str(j.id),
                        "company": j.company_name,
                        "role": j.role_title,
                        "status": j.status,
                        "location": j.location,
                    }
                    if params.include_next_action:
                        job_data["next_action"] = j.next_action
                        job_data["next_action_at"] = j.next_action_at.isoformat() if j.next_action_at else None
                        
                    if params.include_contact:
                        contacts = await contact_repo.list_for_job(j.id)
                        if contacts:
                            job_data["contact"] = {"name": contacts[0].name, "email": contacts[0].email}
                        else:
                            job_data["contact"] = None
                            
                    output.jobs.append(job_data)
                    
                output.success = True
                return output


@dataclass
class ListRemindersInput:
    user_id: str
    status_filter: str = "pending"
    date_range_start: Optional[datetime] = None
    date_range_end: Optional[datetime] = None
    company_filter: Optional[str] = None
    limit: int = 10

@dataclass
class ListRemindersOutput:
    success: bool
    reminders: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

class ListRemindersTool:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def execute(self, params: ListRemindersInput) -> ListRemindersOutput:
        async with self.session_factory() as session:
            async with session.begin():
                output = ListRemindersOutput(success=False)
                
                stmt = select(Reminder).where(Reminder.status == params.status_filter)
                
                if params.date_range_start:
                    stmt = stmt.where(Reminder.reminder_at >= params.date_range_start)
                if params.date_range_end:
                    stmt = stmt.where(Reminder.reminder_at <= params.date_range_end)
                    
                stmt = stmt.order_by(Reminder.reminder_at.asc())
                
                result = await session.execute(stmt)
                reminders = result.scalars().all()
                
                filtered = []
                for r in reminders:
                    company_name = None
                    if r.job_id:
                        job_stmt = select(Job).where(Job.id == r.job_id)
                        job = (await session.execute(job_stmt)).scalar_one_or_none()
                        if job:
                            company_name = job.company_name
                            
                    if params.company_filter:
                        if not company_name or params.company_filter.lower() not in company_name.lower():
                            continue
                            
                    filtered.append((r, company_name))
                    
                filtered = filtered[:params.limit]
                
                for r, comp in filtered:
                    output.reminders.append({
                        "id": str(r.id),
                        "company": comp,
                        "task": r.task,
                        "when": _friendly_reminder_time(r.reminder_at),
                        "time": r.reminder_at.isoformat() if r.reminder_at else None,
                        "status": r.status,
                        "contact": r.contact_name,
                        "source_summary": r.source_summary
                    })
                    
                output.success = True
                return output
