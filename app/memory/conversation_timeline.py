from typing import Optional, Sequence
import uuid
from app.db.repositories import TimelineRepository
from app.db.models import ConversationTimeline

class ConversationTimelineService:
    def __init__(self, repo: TimelineRepository):
        self.repo = repo

    async def record_user_message(self, user_id: str, chat_id: str, message_id: str) -> ConversationTimeline:
        return await self.repo.record_turn(
            user_id=user_id,
            chat_id=chat_id,
            message_id=message_id,
            turn_type="user_message"
        )

    async def record_bot_response(self, user_id: str, chat_id: str, message_id: str, 
                                  card_type: Optional[str] = None,
                                  related_job_id: Optional[uuid.UUID] = None,
                                  related_reminder_id: Optional[uuid.UUID] = None) -> ConversationTimeline:
        return await self.repo.record_turn(
            user_id=user_id,
            chat_id=chat_id,
            message_id=message_id,
            turn_type="bot_response",
            related_job_id=related_job_id,
            related_reminder_id=related_reminder_id,
            metadata_json={"card_type": card_type} if card_type else None
        )

    async def get_turn(self, message_id: str) -> Optional[ConversationTimeline]:
        return await self.repo.find_by_message_id(message_id)
        
    async def get_recent_turns(self, user_id: str, chat_id: str, limit: int = 50) -> Sequence[ConversationTimeline]:
        return await self.repo.find_recent(user_id, chat_id, limit)
