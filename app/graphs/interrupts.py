from typing import TypedDict, Optional, Any

class BaseInterruptPayload(TypedDict, total=False):
    type: str
    message: str

class MissingReminderTimePayload(BaseInterruptPayload):
    task: str

class ReminderConfirmationPayload(BaseInterruptPayload):
    reminder_id: str
    action: str

class MissingCompanyOrJobPayload(BaseInterruptPayload):
    pass

class CompanyContextMismatchPayload(BaseInterruptPayload):
    active_company: str
    input_company: str

class DestructiveActionConfirmationPayload(BaseInterruptPayload):
    target_type: str
    target_id: str
    action: str

class AmbiguousReminderTargetPayload(BaseInterruptPayload):
    options: list[str]

class SaveNoteConfirmationPayload(BaseInterruptPayload):
    job_id: str
    notes_summary: str
