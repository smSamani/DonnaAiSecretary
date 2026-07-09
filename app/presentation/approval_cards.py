"""Per-scenario approval cards for the bounded agent's write actions (TASK 008).

Every sensitive/destructive write the agent proposes renders a distinct, clear card with
scenario-appropriate wording and typed ButtonSpec buttons. Destructive deletes get an
extra-cautious card + a distinct confirm action so an accidental tap is less likely.

Each builder returns (CardPayload, List[List[ButtonSpec]]). `build_approval_for_tool` is the
dispatcher the agent uses; it maps a proposed tool call to the right card + buttons and reports
whether the action is destructive.
"""
from typing import Any, Dict, List, Tuple

from app.presentation.cards import CardPayload, CardSection
from app.presentation.buttons import ButtonSpec, build_approval_keyboard


def _confirm_footer(destructive: bool = False) -> str:
    return "This permanently deletes data. Are you sure?" if destructive else "Shall I go ahead?"


def build_save_application_approval(approval_id: str, args: Dict[str, Any]) -> Tuple[CardPayload, List[List[ButtonSpec]]]:
    company = args.get("company_name") or args.get("company") or "this company"
    role = args.get("role_title") or args.get("role")
    sections = [CardSection(title="Company", content=str(company))]
    if role:
        sections.append(CardSection(title="Role", content=str(role)))
    card = CardPayload(
        title="💾 Save application?",
        sections=sections,
        footer=_confirm_footer(),
        style="approval_save",
    )
    return card, build_approval_keyboard(approval_id)


def build_update_case_approval(approval_id: str, args: Dict[str, Any]) -> Tuple[CardPayload, List[List[ButtonSpec]]]:
    summary = args.get("summary") or "Log this follow-up"
    event_type = args.get("event_type")
    sections = [CardSection(title="Update", content=str(summary))]
    if event_type:
        sections.append(CardSection(title="Type", content=str(event_type).replace("_", " ")))
    card = CardPayload(
        title="✏️ Update this case?",
        sections=sections,
        footer=_confirm_footer(),
        style="approval_update",
    )
    return card, build_approval_keyboard(approval_id)


def _friendly_when(when) -> str:
    """Turn an ISO datetime into a readable local time; leave other text as-is."""
    if not when:
        return ""
    try:
        from datetime import datetime
        dt = datetime.fromisoformat(str(when))
        return dt.strftime("%A %d %b, %H:%M")
    except (ValueError, TypeError):
        return str(when)


def build_reminder_approval(approval_id: str, args: Dict[str, Any]) -> Tuple[CardPayload, List[List[ButtonSpec]]]:
    task = args.get("task") or "this task"
    when = _friendly_when(args.get("when_local") or args.get("time_text"))
    sections = [CardSection(title="Reminder", content=str(task))]
    if when:
        sections.append(CardSection(title="When", content=str(when)))
    card = CardPayload(
        title="⏰ Set this reminder?",
        sections=sections,
        footer=_confirm_footer(),
        style="approval_reminder",
    )
    return card, build_approval_keyboard(approval_id)


def build_close_case_approval(approval_id: str, args: Dict[str, Any]) -> Tuple[CardPayload, List[List[ButtonSpec]]]:
    card = CardPayload(
        title="📁 Close this case?",
        sections=[CardSection(content="I'll mark this application closed. You can still see it in history.")],
        footer=_confirm_footer(),
        style="approval_close",
    )
    return card, build_approval_keyboard(approval_id)


def build_delete_case_approval(approval_id: str, args: Dict[str, Any]) -> Tuple[CardPayload, List[List[ButtonSpec]]]:
    card = CardPayload(
        title="🗑️ Permanently delete this case?",
        sections=[CardSection(content="This removes the application and its history for good. This cannot be undone.")],
        footer=_confirm_footer(destructive=True),
        style="approval_delete",
    )
    return card, build_approval_keyboard(approval_id, destructive=True)


def build_clear_reminders_approval(approval_id: str, args: Dict[str, Any]) -> Tuple[CardPayload, List[List[ButtonSpec]]]:
    card = CardPayload(
        title="🗑️ Clear ALL your reminders?",
        sections=[CardSection(content="This permanently deletes every pending reminder you have. This cannot be undone.")],
        footer=_confirm_footer(destructive=True),
        style="approval_clear_reminders",
    )
    return card, build_approval_keyboard(approval_id, destructive=True)


def build_delete_reminder_approval(approval_id: str, args: Dict[str, Any]) -> Tuple[CardPayload, List[List[ButtonSpec]]]:
    card = CardPayload(
        title="🗑️ Delete this reminder?",
        sections=[CardSection(content="This removes the reminder for good.")],
        footer=_confirm_footer(destructive=True),
        style="approval_delete_reminder",
    )
    return card, build_approval_keyboard(approval_id, destructive=True)


# tool name -> (builder, destructive)
_DISPATCH = {
    "save_application": (build_save_application_approval, False),
    "update_case": (build_update_case_approval, False),
    "create_reminder": (build_reminder_approval, False),
    "close_case": (build_close_case_approval, False),
    "delete_case": (build_delete_case_approval, True),
    "delete_reminder": (build_delete_reminder_approval, True),
    "clear_reminders": (build_clear_reminders_approval, True),
}


def _generic_approval(approval_id: str, tool_name: str, args: Dict[str, Any]) -> Tuple[CardPayload, List[List[ButtonSpec]]]:
    card = CardPayload(
        title="Confirm action?",
        sections=[CardSection(content=f"Run {str(tool_name).replace('_', ' ')}.")],
        footer=_confirm_footer(),
        style="approval_generic",
    )
    return card, build_approval_keyboard(approval_id)


def build_approval_for_tool(
    tool_name: str, args: Dict[str, Any], approval_id: str
) -> Tuple[CardPayload, List[List[ButtonSpec]], bool]:
    """Return (card, buttons, destructive) for a proposed write tool call."""
    entry = _DISPATCH.get(str(tool_name))
    # reminder_action with a destructive sub-action (cancel/delete) is treated cautiously.
    if entry is None and str(tool_name) == "reminder_action":
        sub = str((args or {}).get("action") or "").lower()
        destructive = sub in {"delete", "cancel"}
        card = CardPayload(
            title="Confirm reminder change?",
            sections=[CardSection(content=f"{sub or 'update'} this reminder.")],
            footer=_confirm_footer(destructive),
            style="approval_reminder_action",
        )
        return card, build_approval_keyboard(approval_id, destructive=destructive), destructive
    if entry is None:
        card, buttons = _generic_approval(approval_id, tool_name, args or {})
        return card, buttons, False
    builder, destructive = entry
    card, buttons = builder(approval_id, args or {})
    return card, buttons, destructive


def card_to_summary_text(card: CardPayload) -> str:
    """Flatten a card to a short plain-text summary for the agent's final_response."""
    parts = [card.title] if card.title else []
    for sec in card.sections:
        if sec.content:
            parts.append(str(sec.content))
    if card.footer:
        parts.append(card.footer)
    return "\n".join(p for p in parts if p).strip()
