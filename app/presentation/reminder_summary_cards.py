"""Cards for proactively delivered (due) reminders.

Used by the ReminderDeliveryWorker to render a due reminder — the task plus, when
the reminder is linked to a case, a short job summary so the user has context — and
to attach the existing Mark Done / Edit Time / Cancel buttons so they can act inline.
"""
from typing import Optional

from app.presentation.cards import CardPayload, CardSection
from app.presentation.buttons import build_reminder_keyboard


def _format_local(dt, tz_name: str = "Europe/London") -> Optional[str]:
    if dt is None:
        return None
    try:
        import dateutil.tz
        from datetime import timezone

        tz = dateutil.tz.gettz(tz_name) or timezone.utc
        aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        return aware.astimezone(tz).strftime("%Y-%m-%d %H:%M %Z")
    except Exception:
        try:
            return dt.strftime("%Y-%m-%d %H:%M")
        except Exception:
            return None


def build_reminder_due_card(reminder, job=None, tz_name: str = "Europe/London") -> CardPayload:
    """
    Build the card pushed when a reminder falls due.

    reminder: a Reminder ORM row (task, reminder_at, job_id, id).
    job: optional Job ORM row linked to the reminder, for context.
    """
    sections = []

    task_text = getattr(reminder, "task", None) or "(no task text)"
    sections.append(CardSection(title="Task", content=task_text))

    if job is not None:
        lines = []
        company = getattr(job, "company_name", None)
        role = getattr(job, "role_title", None)
        header = company or "Case"
        if role:
            header = f"{header} — {role}"
        lines.append(header)

        status = getattr(job, "status", None)
        if status:
            lines.append(f"Status: {status}")
        last_contacted = _format_local(getattr(job, "last_contacted_at", None), tz_name)
        if last_contacted:
            lines.append(f"Last contact: {last_contacted}")
        next_action = getattr(job, "next_action", None)
        if next_action:
            lines.append(f"Next: {next_action}")

        sections.append(CardSection(title="Case", content="\n".join(lines)))

    due_local = _format_local(getattr(reminder, "reminder_at", None), tz_name)
    footer = f"Due {due_local}" if due_local else None

    reminder_id = getattr(reminder, "id", None)
    buttons = build_reminder_keyboard(str(reminder_id)) if reminder_id is not None else []

    return CardPayload(
        title="⏰ Reminder",
        sections=sections,
        footer=footer,
        style="reminder_due",
        related_job_id=getattr(job, "id", None) if job is not None else None,
        related_reminder_id=reminder_id,
        buttons=buttons,
    )
