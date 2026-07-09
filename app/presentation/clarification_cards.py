from typing import List, Optional
from app.presentation.cards import CardPayload, CardSection
from app.presentation.buttons import ButtonSpec

def build_missing_reminder_time_card(task: str) -> CardPayload:
    return CardPayload(
        title="❓ Missing time",
        sections=[CardSection(content=f"What time should I remind you about '{task}'?")]
    )

def build_ambiguous_company_card(clarification_question: str) -> CardPayload:
    return CardPayload(
        title="❓ Which company?",
        sections=[CardSection(content=clarification_question)]
    )

def build_company_context_mismatch_card(
    found_company: str,
    found_company_id: str,
    context_company: str,
    context_company_id: str
) -> CardPayload:
    buttons = [
        [ButtonSpec(text=found_company, callback_data=f"agent:save:company:{found_company_id}")],
        [ButtonSpec(text=f"Attach to {context_company}", callback_data=f"agent:save:company:{context_company_id}")],
        [ButtonSpec(text="Cancel", callback_data="agent:save:cancel")]
    ]
    return CardPayload(
        title="❓ Company mismatch",
        sections=[CardSection(content="I found a different company in your note.")],
        buttons=buttons
    )

def build_destructive_action_confirmation_card(action_desc: str, thread_id: str) -> CardPayload:
    from app.presentation.buttons import build_interrupt_keyboard
    return CardPayload(
        title="⚠️ Confirmation Required",
        sections=[CardSection(content=f"Are you sure you want to {action_desc}?")],
        buttons=build_interrupt_keyboard(thread_id)
    )

def build_ambiguous_reminder_target_card(clarification_question: str) -> CardPayload:
    return CardPayload(
        title="❓ Which reminder?",
        sections=[CardSection(content=clarification_question)]
    )
