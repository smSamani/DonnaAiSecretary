from typing import Optional, List
from datetime import datetime
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo
    
from app.presentation.cards import CardPayload, CardSection

def format_time(dt: datetime, tz_name: str = "UTC") -> str:
    tz = ZoneInfo(tz_name)
    local_dt = dt.astimezone(tz)
    # Windows doesn't support %-d, so handle carefully or use lstrip
    day = local_dt.strftime("%d").lstrip("0")
    return local_dt.strftime(f"%a, {day} %b at %H:%M %Z")

def build_reminder_set_card(
    task: str,
    reminder_at: datetime,
    timezone: str = "UTC",
    company: Optional[str] = None,
    contact_name: Optional[str] = None,
    contact_phone: Optional[str] = None,
    reminder_id: Optional[str] = None,
    job_id: Optional[str] = None,
    title: str = "⏰ Reminder set"
) -> CardPayload:
    sections = []
    
    if company:
        sections.append(CardSection(title="Company", content=company))
        
    sections.append(CardSection(title="Task", content=task))
    sections.append(CardSection(title="Time", content=format_time(reminder_at, timezone)))
    
    if contact_name or contact_phone:
        contact_content = ""
        if contact_name:
            contact_content += contact_name
        if contact_phone:
            if contact_content:
                contact_content += "\n"
            contact_content += contact_phone
        sections.append(CardSection(title="Contact", content=contact_content))

    buttons = []
    if reminder_id:
        from app.presentation.buttons import build_reminder_keyboard
        rem_kb = build_reminder_keyboard(reminder_id)
        buttons.extend(rem_kb)
        
    if job_id:
        from app.presentation.buttons import build_job_context_keyboard
        job_kb = build_job_context_keyboard(job_id)
        buttons.extend(job_kb)

    return CardPayload(
        title=title,
        sections=sections,
        buttons=buttons
    )

def build_missing_time_card(task: str) -> CardPayload:
    return CardPayload(
        title="⏰ Missing Time",
        sections=[
            CardSection(content=f"When would you like me to remind you about:\n'{task}'?")
        ]
    )
