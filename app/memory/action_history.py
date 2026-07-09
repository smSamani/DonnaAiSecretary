import uuid
from typing import Optional, Dict, Any

from sqlalchemy.exc import IntegrityError

from app.db.repositories import ActionHistoryRepository
from app.db.models import DurableActionHistory

class ActionHistoryService:
    def __init__(self, repository: ActionHistoryRepository):
        self.repository = repository

    async def check_duplicate(self, idempotency_key: str) -> Optional[DurableActionHistory]:
        """
        Check if an action has already been performed or is pending.
        """
        return await self.repository.find_by_idempotency_key(idempotency_key)

    async def start_action(
        self, 
        user_id: str, 
        chat_id: str, 
        action_type: str, 
        idempotency_key: str, 
        target_type: Optional[str] = None,
        target_id: Optional[str] = None,
        before_snapshot: Optional[Dict[str, Any]] = None
    ) -> DurableActionHistory:
        """
        Start tracking a new action.
        """
        try:
            async with self.repository.session.begin_nested():
                return await self.repository.create_pending(
                    user_id=user_id,
                    chat_id=chat_id,
                    action_type=action_type,
                    idempotency_key=idempotency_key,
                    target_type=target_type,
                    target_id=target_id,
                    before_snapshot=before_snapshot
                )
        except IntegrityError:
            existing = await self.repository.find_by_idempotency_key(idempotency_key)
            if existing:
                return existing
            raise

    async def mark_success(self, action_id: uuid.UUID, after_snapshot: Optional[Dict[str, Any]] = None) -> Optional[DurableActionHistory]:
        """
        Mark an action as successfully completed.
        """
        return await self.repository.mark_succeeded(action_id=action_id, after_snapshot=after_snapshot)

    async def mark_failure(self, action_id: uuid.UUID, error_summary: str) -> Optional[DurableActionHistory]:
        """
        Mark an action as failed.
        """
        return await self.repository.mark_failed(action_id=action_id, error_summary=error_summary)

    async def mark_skipped(self, action_id: uuid.UUID, reason: str) -> Optional[DurableActionHistory]:
        """
        Mark an action as skipped (e.g. duplicate).
        """
        return await self.repository.mark_skipped(action_id=action_id, reason=reason)
