from typing import Optional
from app.presentation.cards import CardPayload, CardSection

def build_answer_card(
    company: str,
    what_we_know: Optional[str] = None,
    contact_name: Optional[str] = None,
    contact_phone: Optional[str] = None,
    contact_email: Optional[str] = None,
    open_reminder: Optional[str] = None
) -> CardPayload:
    sections = []
    
    if what_we_know:
        sections.append(CardSection(title="What we know", content=what_we_know))
        
    contact_lines = []
    if contact_name:
        contact_lines.append(contact_name)
    if contact_phone:
        contact_lines.append(contact_phone)
    if contact_email:
        contact_lines.append(contact_email)
        
    if contact_lines:
        sections.append(CardSection(title="Contact", content="\n".join(contact_lines)))
        
    if open_reminder:
        sections.append(CardSection(title="Open reminder", content=open_reminder))
        
    return CardPayload(
        title=f"📌 {company}",
        sections=sections
    )

def build_no_memory_card(company: str) -> CardPayload:
    return CardPayload(
        title=f"📌 {company}",
        sections=[
            CardSection(content="I don't have any saved notes or applications for this company.")
        ]
    )

def build_ambiguous_company_card(clarification_question: str) -> CardPayload:
    return CardPayload(
        title="❓ Which company?",
        sections=[
            CardSection(content=clarification_question)
        ]
    )
