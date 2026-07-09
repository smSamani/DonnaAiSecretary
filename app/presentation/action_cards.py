from app.presentation.cards import CardPayload, CardSection

def build_reminder_completed_card(task: str) -> CardPayload:
    return CardPayload(
        title="✅ Reminder completed",
        sections=[
            CardSection(title="Task", content=task),
            CardSection(title="Status", content="Pending → Done")
        ]
    )

def build_reminder_cancelled_card(task: str) -> CardPayload:
    return CardPayload(
        title="🚫 Reminder cancelled",
        sections=[
            CardSection(title="Task", content=task),
            CardSection(title="Status", content="Pending → Cancelled")
        ]
    )

def build_reminder_updated_card(task: str, old_time_str: str, new_time_str: str) -> CardPayload:
    return CardPayload(
        title="✏️ Reminder updated",
        sections=[
            CardSection(title="Task", content=task),
            CardSection(title="Time", content=f"{old_time_str} → {new_time_str}")
        ]
    )
