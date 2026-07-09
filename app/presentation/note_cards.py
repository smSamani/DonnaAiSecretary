from typing import Optional
from app.presentation.cards import CardPayload, CardSection

def build_note_saved_card(
    company: str, 
    role: Optional[str] = None, 
    is_new: bool = False, 
    is_correction: bool = False,
    warnings: Optional[str] = None
) -> CardPayload:
    title = "📝 Application note saved"
    if is_correction:
        title = "📝 Correction saved"
        
    sections = [
        CardSection(title="Company", content=company)
    ]
    if role:
        sections.append(CardSection(title="Role", content=role))
        
    if warnings:
        sections.append(CardSection(title="Warnings", content=warnings))
        
    memory_update_text = "Saved as an update to an existing application."
    if is_new:
        memory_update_text = "Saved as a new application for future recall."
    elif is_correction:
        memory_update_text = "Application record corrected."
        
    sections.append(CardSection(title="Memory updated", content=memory_update_text))
    
    return CardPayload(
        title=title,
        sections=sections
    )

def build_clarification_required_card(reason: str) -> CardPayload:
    return CardPayload(
        title="❓ Clarification Required",
        sections=[
            CardSection(content=reason)
        ]
    )
