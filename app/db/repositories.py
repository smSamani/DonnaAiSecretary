import uuid
from typing import Optional, List, Dict, Any, Sequence
from datetime import datetime

from sqlalchemy import select, and_, or_, update, case, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Job, Contact, Reminder, ConversationTimeline,
    DurableActionHistory, RawInput, JobChunk, JobEvent, JobAlias
)

class BaseRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

class JobRepository(BaseRepository):
    async def create_job(self, company_name: str, role_title: Optional[str] = None, **kwargs) -> Job:
        job = Job(company_name=company_name, role_title=role_title, **kwargs)
        self.session.add(job)
        await self.session.flush()
        return job

    async def find_by_company_name(self, company_name: str) -> Sequence[Job]:
        stmt = select(Job).where(Job.company_name == company_name)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def find_by_company_and_role(self, company_name: str, role_title: str) -> Optional[Job]:
        stmt = select(Job).where(and_(Job.company_name == company_name, Job.role_title == role_title))
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_job(self, job_id: uuid.UUID, **kwargs) -> Optional[Job]:
        stmt = update(Job).where(Job.id == job_id).values(**kwargs).returning(Job)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def get_job(self, job_id: uuid.UUID) -> Optional[Job]:
        stmt = select(Job).where(Job.id == job_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_open_jobs(self) -> Sequence[Job]:
        # Consider jobs with status not explicitly closed or rejected
        stmt = select(Job).where(
            or_(
                Job.status.is_(None),
                ~Job.status.in_(["Rejected", "Closed", "Offer Accepted", "Offer Declined"])
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def close_job(self, job_id: uuid.UUID, status: str = "closed") -> Optional[Job]:
        """Soft-close a case by setting its status. Non-destructive."""
        return await self.update_job(job_id, status=status)

    async def delete_job(self, job_id: uuid.UUID) -> bool:
        """
        Hard-delete a Job and its children (Contact, JobEvent, JobChunk, JobAlias), and
        NULL the job_id on dependent Reminder + ConversationTimeline rows so those survive.
        Returns True if a job row existed and was deleted, False otherwise (safe no-op).
        """
        existing = await self.get_job(job_id)
        if existing is None:
            return False

        # Detach dependents that should outlive the case.
        await self.session.execute(
            update(Reminder).where(Reminder.job_id == job_id).values(job_id=None)
        )
        await self.session.execute(
            update(ConversationTimeline)
            .where(ConversationTimeline.related_job_id == job_id)
            .values(related_job_id=None)
        )

        # Delete owned children before the parent (no FK cascade is defined).
        await self.session.execute(delete(JobChunk).where(JobChunk.job_id == job_id))
        await self.session.execute(delete(JobEvent).where(JobEvent.job_id == job_id))
        await self.session.execute(delete(Contact).where(Contact.job_id == job_id))
        await self.session.execute(delete(JobAlias).where(JobAlias.job_id == job_id))
        await self.session.execute(delete(Job).where(Job.id == job_id))
        await self.session.flush()
        return True

class ContactRepository(BaseRepository):
    async def create_contact(self, job_id: uuid.UUID, name: str, **kwargs) -> Contact:
        contact = Contact(job_id=job_id, name=name, **kwargs)
        self.session.add(contact)
        await self.session.flush()
        return contact

    async def list_for_job(self, job_id: uuid.UUID) -> Sequence[Contact]:
        stmt = select(Contact).where(Contact.job_id == job_id)
        result = await self.session.execute(stmt)
        return result.scalars().all()

class JobEventRepository(BaseRepository):
    async def create_event(self, job_id: uuid.UUID, event_type: str, summary: str, **kwargs) -> JobEvent:
        event = JobEvent(job_id=job_id, event_type=event_type, summary=summary, **kwargs)
        self.session.add(event)
        await self.session.flush()
        return event

    async def list_for_job(self, job_id: uuid.UUID) -> Sequence[JobEvent]:
        stmt = select(JobEvent).where(JobEvent.job_id == job_id).order_by(JobEvent.id.asc())
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def update_contact(self, contact_id: uuid.UUID, **kwargs) -> Optional[Contact]:
        stmt = update(Contact).where(Contact.id == contact_id).values(**kwargs).returning(Contact)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

class ReminderRepository(BaseRepository):
    async def create_reminder(self, task: str, reminder_at: datetime, status: str = "pending", **kwargs) -> Reminder:
        reminder = Reminder(task=task, reminder_at=reminder_at, status=status, **kwargs)
        self.session.add(reminder)
        await self.session.flush()
        return reminder

    async def get_reminder(self, reminder_id: uuid.UUID) -> Optional[Reminder]:
        stmt = select(Reminder).where(Reminder.id == reminder_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def mark_done(self, reminder_id: uuid.UUID, completed_at: datetime) -> Optional[Reminder]:
        stmt = update(Reminder).where(Reminder.id == reminder_id).values(
            status="done", completed_at=completed_at
        ).returning(Reminder)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def cancel_reminder(self, reminder_id: uuid.UUID, cancelled_at: datetime) -> Optional[Reminder]:
        stmt = update(Reminder).where(Reminder.id == reminder_id).values(
            status="cancelled", cancelled_at=cancelled_at
        ).returning(Reminder)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def list_pending(self, up_to: datetime) -> Sequence[Reminder]:
        stmt = select(Reminder).where(
            and_(Reminder.status == "pending", Reminder.reminder_at <= up_to)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def list_for_job(self, job_id: uuid.UUID) -> Sequence[Reminder]:
        stmt = select(Reminder).where(Reminder.job_id == job_id)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def list_due(self, now: datetime, limit: int = 20) -> Sequence[Reminder]:
        """
        Reminders that are due and not yet delivered: pending, reminder_at <= now,
        delivered_at IS NULL. Oldest-due first. Used by the proactive delivery worker.
        """
        stmt = (
            select(Reminder)
            .where(and_(
                Reminder.status == "pending",
                Reminder.reminder_at <= now,
                Reminder.delivered_at.is_(None),
            ))
            .order_by(Reminder.reminder_at.asc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def list_active(self, now: datetime, limit: int = 50) -> Sequence[Reminder]:
        """
        Pending reminders the worker may act on: either due-and-not-yet-delivered (first send)
        OR already delivered (candidates for follow-up nudges/escalation). Oldest first.
        """
        stmt = (
            select(Reminder)
            .where(and_(
                Reminder.status == "pending",
                or_(Reminder.reminder_at <= now, Reminder.delivered_at.is_not(None)),
            ))
            .order_by(Reminder.reminder_at.asc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def set_escalation(
        self, reminder_id: uuid.UUID, *, stage: int, last_at: datetime, delivered_at: Optional[datetime] = None
    ) -> Optional[dict]:
        """Persist the nudge/escalation stage + timestamp in the reminder metadata."""
        rem = await self.get_reminder(reminder_id)
        if rem is None:
            return None
        meta = dict(rem.metadata_json or {})
        meta["esc_stage"] = int(stage)
        meta["esc_last_at"] = last_at.isoformat()
        values: Dict[str, Any] = {"metadata_json": meta}
        if delivered_at is not None:
            values["delivered_at"] = delivered_at
        await self.session.execute(update(Reminder).where(Reminder.id == reminder_id).values(**values))
        await self.session.flush()
        return meta

    async def mark_delivered(self, reminder_id: uuid.UUID, delivered_at: datetime) -> Optional[Reminder]:
        """
        Stamp delivered_at after a successful proactive send. Leaves status='pending'
        so Mark Done / Cancel still work on the delivered card.
        """
        stmt = update(Reminder).where(Reminder.id == reminder_id).values(
            delivered_at=delivered_at
        ).returning(Reminder)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def delete_reminder(self, reminder_id: uuid.UUID) -> bool:
        """
        Hard-delete a reminder row. Returns True if a row was deleted, False if it did
        not exist (safe no-op). Soft cancel_reminder remains available separately.
        """
        existing = await self.get_reminder(reminder_id)
        if existing is None:
            return False
        await self.session.execute(delete(Reminder).where(Reminder.id == reminder_id))
        await self.session.flush()
        return True

    async def list_pending_for_chat(self, chat_id: str) -> Sequence[Reminder]:
        """
        Pending reminders belonging to a chat (matched via metadata_json chat_id).
        Filters in Python so it works on both PostgreSQL and SQLite. Used for bulk
        operations so the agent never has to guess reminder ids.
        """
        stmt = select(Reminder).where(Reminder.status == "pending").order_by(Reminder.reminder_at.asc())
        rows = (await self.session.execute(stmt)).scalars().all()
        target = str(chat_id)
        return [r for r in rows if str((r.metadata_json or {}).get("chat_id")) == target]

    async def clear_pending_for_chat(self, chat_id: str) -> int:
        """
        Hard-delete all pending reminders for a chat. Returns how many were deleted.
        Works off the DB's real rows (not caller-supplied ids), so 'clear my reminders'
        can never act on a hallucinated id.
        """
        rows = await self.list_pending_for_chat(chat_id)
        ids = [r.id for r in rows]
        if ids:
            await self.session.execute(delete(Reminder).where(Reminder.id.in_(ids)))
            await self.session.flush()
        return len(ids)

class TimelineRepository(BaseRepository):
    async def record_turn(self, user_id: str, chat_id: str, message_id: str, turn_type: str, **kwargs) -> ConversationTimeline:
        turn = ConversationTimeline(
            user_id=user_id, chat_id=chat_id, message_id=message_id, turn_type=turn_type, **kwargs
        )
        self.session.add(turn)
        await self.session.flush()
        return turn

    async def find_recent(self, user_id: str, chat_id: str, limit: int = 50) -> Sequence[ConversationTimeline]:
        stmt = select(ConversationTimeline).where(
            and_(ConversationTimeline.user_id == user_id, ConversationTimeline.chat_id == chat_id)
        ).order_by(ConversationTimeline.created_at.desc()).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def find_by_message_id(self, message_id: str) -> Optional[ConversationTimeline]:
        stmt = select(ConversationTimeline).where(ConversationTimeline.message_id == message_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

class ActionHistoryRepository(BaseRepository):
    async def create_pending(self, user_id: str, chat_id: str, action_type: str, idempotency_key: str, **kwargs) -> DurableActionHistory:
        action = DurableActionHistory(
            user_id=user_id, chat_id=chat_id, action_type=action_type, idempotency_key=idempotency_key, status="pending", **kwargs
        )
        self.session.add(action)
        await self.session.flush()
        return action

    async def mark_succeeded(self, action_id: uuid.UUID, after_snapshot: Optional[Dict[str, Any]] = None) -> Optional[DurableActionHistory]:
        values = {"status": "succeeded"}
        if after_snapshot is not None:
            values["after_snapshot"] = after_snapshot
        stmt = update(DurableActionHistory).where(DurableActionHistory.id == action_id).values(**values).returning(DurableActionHistory)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def mark_failed(self, action_id: uuid.UUID, error_summary: str) -> Optional[DurableActionHistory]:
        stmt = update(DurableActionHistory).where(DurableActionHistory.id == action_id).values(
            status="failed", error_summary=error_summary
        ).returning(DurableActionHistory)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def mark_skipped(self, action_id: uuid.UUID, reason: str) -> Optional[DurableActionHistory]:
        stmt = update(DurableActionHistory).where(DurableActionHistory.id == action_id).values(
            status="skipped_duplicate", error_summary=reason
        ).returning(DurableActionHistory)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def find_by_idempotency_key(self, idempotency_key: str) -> Optional[DurableActionHistory]:
        stmt = select(DurableActionHistory).where(DurableActionHistory.idempotency_key == idempotency_key)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

class RawInputRepository(BaseRepository):
    async def create_raw_input(self, user_id: str, chat_id: str, message_id: str, input_type: str, content: str, **kwargs) -> RawInput:
        raw_input = RawInput(user_id=user_id, chat_id=chat_id, message_id=message_id, input_type=input_type, content=content, **kwargs)
        self.session.add(raw_input)
        await self.session.flush()
        return raw_input

    async def get_raw_input(self, raw_input_id: uuid.UUID) -> Optional[RawInput]:
        stmt = select(RawInput).where(RawInput.id == raw_input_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

class SemanticChunkRepository(BaseRepository):
    async def create_chunk(self, job_id: uuid.UUID, chunk_text: str, **kwargs) -> JobChunk:
        chunk = JobChunk(job_id=job_id, chunk_text=chunk_text, **kwargs)
        self.session.add(chunk)
        await self.session.flush()
        return chunk

    async def list_for_job(self, job_id: uuid.UUID) -> Sequence[JobChunk]:
        stmt = select(JobChunk).where(JobChunk.job_id == job_id)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def search(self, embedding: List[float], limit: int = 5) -> Sequence[JobChunk]:
        """
        Nearest-neighbour semantic search over JobChunk.embedding using pgvector cosine
        distance. Only runs on PostgreSQL; on other backends (e.g. SQLite in tests) or when
        no embedding is given it returns [] so the resolver degrades gracefully.
        """
        if not embedding:
            return []
        dialect = ""
        try:
            dialect = self.session.bind.dialect.name if self.session.bind else ""
        except Exception:
            dialect = ""
        if dialect != "postgresql":
            return []
        try:
            stmt = (
                select(JobChunk)
                .where(JobChunk.embedding.is_not(None))
                .order_by(JobChunk.embedding.cosine_distance(embedding))
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            return result.scalars().all()
        except Exception:
            return []

class JobAliasRepository(BaseRepository):
    async def create_alias(self, job_id: uuid.UUID, alias: str) -> Optional[JobAlias]:
        """Store a normalized (lowercased, trimmed) alias. Idempotent on (job_id, alias)."""
        normalized = (alias or "").strip().lower()
        if not normalized:
            return None
        existing = await self.session.execute(
            select(JobAlias).where(
                and_(JobAlias.job_id == job_id, JobAlias.alias == normalized)
            )
        )
        found = existing.scalar_one_or_none()
        if found is not None:
            return found
        row = JobAlias(job_id=job_id, alias=normalized)
        self.session.add(row)
        await self.session.flush()
        return row

    async def find_jobs_by_alias(self, alias: str) -> Sequence[Job]:
        """Case-insensitive alias match -> the Job rows. Empty if none."""
        normalized = (alias or "").strip().lower()
        if not normalized:
            return []
        stmt = (
            select(Job)
            .join(JobAlias, JobAlias.job_id == Job.id)
            .where(JobAlias.alias == normalized)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def list_for_job(self, job_id: uuid.UUID) -> Sequence[JobAlias]:
        stmt = select(JobAlias).where(JobAlias.job_id == job_id)
        result = await self.session.execute(stmt)
        return result.scalars().all()

class PendingClarificationRepository(BaseRepository):
    async def create_pending(
        self, user_id: str, chat_id: str, pending_intent: str, interrupt_type: str,
        resume_thread_id: str, original_text: Optional[str] = None, **kwargs
    ) -> Any:  # Returning Any to avoid circular import if not explicitly imported, or I can import PendingClarification
        from app.db.models import PendingClarification
        
        pending = PendingClarification(
            user_id=user_id,
            chat_id=chat_id,
            pending_intent=pending_intent,
            interrupt_type=interrupt_type,
            resume_thread_id=resume_thread_id,
            original_text=original_text,
            status="pending",
            **kwargs
        )
        self.session.add(pending)
        await self.session.flush()
        return pending

    async def get_active_for_chat(self, user_id: str, chat_id: str) -> Optional[Any]:
        from app.db.models import PendingClarification
        stmt = select(PendingClarification).where(
            and_(
                PendingClarification.user_id == user_id,
                PendingClarification.chat_id == chat_id,
                PendingClarification.status == "pending"
            )
        ).order_by(
            PendingClarification.updated_at.desc(),
            PendingClarification.created_at.desc(),
            PendingClarification.id.desc(),
        ).limit(1)
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_latest_for_thread(
        self, user_id: str, chat_id: str, resume_thread_id: str
    ) -> Optional[Any]:
        from app.db.models import PendingClarification
        status_rank = case(
            (PendingClarification.status == "pending", 4),
            (PendingClarification.status == "cancelled", 3),
            (PendingClarification.status == "failed", 2),
            else_=1,
        )
        stmt = select(PendingClarification).where(
            and_(
                PendingClarification.user_id == user_id,
                PendingClarification.chat_id == chat_id,
                PendingClarification.resume_thread_id == resume_thread_id,
            )
        ).order_by(
            status_rank.desc(),
            PendingClarification.updated_at.desc(),
            PendingClarification.created_at.desc(),
            PendingClarification.id.desc(),
        ).limit(1)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_status(self, pending_id: uuid.UUID, new_status: str) -> Optional[Any]:
        from app.db.models import PendingClarification
        if isinstance(pending_id, str):
            pending_id = uuid.UUID(pending_id)
        stmt = update(PendingClarification).where(PendingClarification.id == pending_id).values(
            status=new_status
        ).returning(PendingClarification)
        
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def update_pending_state(
        self,
        pending_id: uuid.UUID,
        *,
        pending_intent: Optional[str] = None,
        interrupt_type: Optional[str] = None,
        resume_thread_id: Optional[str] = None,
        original_text: Optional[str] = None,
        extracted_task: Optional[str] = None,
        extracted_company_or_person: Optional[str] = None,
        status: Optional[str] = None,
        metadata_json: Optional[Dict[str, Any]] = None,
    ) -> Optional[Any]:
        from app.db.models import PendingClarification

        if isinstance(pending_id, str):
            pending_id = uuid.UUID(pending_id)

        values: Dict[str, Any] = {}
        for key, value in {
            "pending_intent": pending_intent,
            "interrupt_type": interrupt_type,
            "resume_thread_id": resume_thread_id,
            "original_text": original_text,
            "extracted_task": extracted_task,
            "extracted_company_or_person": extracted_company_or_person,
            "status": status,
            "metadata_json": metadata_json,
        }.items():
            if value is not None:
                values[key] = value

        if not values:
            return await self.get_by_id(pending_id)

        stmt = update(PendingClarification).where(PendingClarification.id == pending_id).values(
            **values
        ).returning(PendingClarification)

        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def get_by_id(self, pending_id: uuid.UUID) -> Optional[Any]:
        from app.db.models import PendingClarification

        if isinstance(pending_id, str):
            pending_id = uuid.UUID(pending_id)
        stmt = select(PendingClarification).where(PendingClarification.id == pending_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
