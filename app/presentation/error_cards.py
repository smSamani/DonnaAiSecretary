from app.presentation.cards import CardPayload, CardSection

def build_unsupported_action_card() -> CardPayload:
    return CardPayload(
        title="❌ Unsupported Action",
        sections=[
            CardSection(content="I cannot do that action yet. I can save a note, create a reminder, or answer questions about saved applications.")
        ]
    )

def build_safe_failure_card() -> CardPayload:
    return CardPayload(
        title="⚠️ Action Failed",
        sections=[
            CardSection(content="I could not complete that safely. Please try again or rephrase the request.")
        ]
    )
