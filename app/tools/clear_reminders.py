import uuid
from typing import List, Optional
from dataclasses import dataclass, field

from app.db.repositories import ReminderRepository, ActionHistoryRepository
from app.memory.action_history import ActionHistoryService
from app.memory.idempotency import build_idempotency_key
from app.agent.result import SAFE_AGENT_FAILURE_TEXT
from app.utils.sanitization import sanitize_string


@dataclass
class ClearRemindersInput:
    user_id: str
    chat_id: str
    message_id: str


@dataclass
class ClearRemindersOutput:
    success: bool
    deleted_count: int = 0
    action_history_id: Optional[str] = None
    warnings: List[str] = field(default_factory=list)


class ClearRemindersTool:
    """
    Bulk-delete every pending reminder in the chat, in ONE approved operation. Operates on
    the DB's actual rows (via chat_id in reminder metadata), so it never depends on the agent
    knowing individual reminder ids. Idempotent + action-history audited. Destructive: must
    only run after approval (enforced by the agent).
    """

    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def execute(self, params: ClearRemindersInput) -> ClearRemindersOutput:
        output = ClearRemindersOutput(success=False)
        failed_action_id = None
        failure_summary = None
        try:
            async with self.session_maker() as session:
                async with session.begin():
                    reminder_repo = ReminderRepository(session)
                    action_service = ActionHistoryService(ActionHistoryRepository(session))

                    idem_key = build_idempotency_key(
                        action_type="clear_reminders",
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        message_id=params.message_id,
                    )
                    dup = await action_service.check_duplicate(idem_key)
                    if dup and dup.status == "succeeded":
                        output.success = True
                        output.action_history_id = str(dup.id)
                        output.deleted_count = int((dup.after_snapshot or {}).get("deleted_count", 0))
                        output.warnings.append("Skipped duplicate clear.")
                        return output

                    pending = await reminder_repo.list_pending_for_chat(params.chat_id)
                    before_count = len(pending)

                    action = await action_service.start_action(
                        user_id=params.user_id,
                        chat_id=params.chat_id,
                        action_type="clear_reminders",
                        idempotency_key=idem_key,
                        target_type="reminder_batch",
                        before_snapshot={"pending_count": before_count},
                    )
                    failed_action_id = action.id

                    try:
                        deleted = await reminder_repo.clear_pending_for_chat(params.chat_id)
                        await action_service.mark_success(action.id, after_snapshot={"deleted_count": deleted})
                        output.success = True
                        output.deleted_count = deleted
                        output.action_history_id = str(action.id)
                        return output
                    except Exception as exc:
                        failure_summary = sanitize_string(str(exc))
                        output.warnings.append(SAFE_AGENT_FAILURE_TEXT)
                        raise
        except Exception:
            if failed_action_id and failure_summary:
                async with self.session_maker() as session:
                    async with session.begin():
                        await ActionHistoryService(ActionHistoryRepository(session)).mark_failure(
                            failed_action_id, failure_summary
                        )
            return output
