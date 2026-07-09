import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy import String, DateTime, JSON, ForeignKey, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import func
from pgvector.sqlalchemy import Vector

class Base(DeclarativeBase):
    pass

class Job(Base):
    __tablename__ = "jobs"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_name: Mapped[str] = mapped_column(String, index=True)
    role_title: Mapped[Optional[str]] = mapped_column(String)
    location: Mapped[Optional[str]] = mapped_column(String)
    work_mode: Mapped[Optional[str]] = mapped_column(String)
    status: Mapped[Optional[str]] = mapped_column(String, index=True)
    source_url: Mapped[Optional[str]] = mapped_column(String)
    applied_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_contacted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    next_action: Mapped[Optional[str]] = mapped_column(String)
    next_action_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    contact_name: Mapped[Optional[str]] = mapped_column(String)
    contact_email: Mapped[Optional[str]] = mapped_column(String)
    contact_phone: Mapped[Optional[str]] = mapped_column(String)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    fit_summary: Mapped[Optional[str]] = mapped_column(Text)
    strengths: Mapped[Optional[List[str]]] = mapped_column(JSON)
    gaps: Mapped[Optional[List[str]]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column("metadata", JSON)

class JobAlias(Base):
    __tablename__ = "job_aliases"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"))
    alias: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class Contact(Base):
    __tablename__ = "contacts"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"))
    name: Mapped[str] = mapped_column(String)
    role: Mapped[Optional[str]] = mapped_column(String)
    email: Mapped[Optional[str]] = mapped_column(String)
    phone: Mapped[Optional[str]] = mapped_column(String)
    linkedin_url: Mapped[Optional[str]] = mapped_column(String)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column("metadata", JSON)

class RawInput(Base):
    __tablename__ = "raw_inputs"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String)
    chat_id: Mapped[str] = mapped_column(String)
    message_id: Mapped[str] = mapped_column(String)
    input_type: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    source_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class JobEvent(Base):
    __tablename__ = "job_events"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"))
    event_type: Mapped[str] = mapped_column(String)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    content: Mapped[Optional[str]] = mapped_column(Text)
    source: Mapped[Optional[str]] = mapped_column(String)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    raw_input_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("raw_inputs.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column("metadata", JSON)

class Reminder(Base):
    __tablename__ = "reminders"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("jobs.id"))
    task: Mapped[str] = mapped_column(String)
    reminder_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String, index=True)
    source_message_id: Mapped[Optional[str]] = mapped_column(String)
    source_summary: Mapped[Optional[str]] = mapped_column(Text)
    contact_name: Mapped[Optional[str]] = mapped_column(String)
    contact_phone: Mapped[Optional[str]] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column("metadata", JSON)

class JobChunk(Base):
    __tablename__ = "job_chunks"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"))
    raw_input_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("raw_inputs.id"))
    event_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("job_events.id"))
    chunk_text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[Optional[List[float]]] = mapped_column(Vector(768))
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column("metadata", JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class ConversationTimeline(Base):
    __tablename__ = "conversation_timeline"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String, index=True)
    chat_id: Mapped[str] = mapped_column(String, index=True)
    message_id: Mapped[str] = mapped_column(String, index=True)
    turn_type: Mapped[str] = mapped_column(String)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    related_job_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("jobs.id"))
    related_reminder_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("reminders.id"))
    related_action_id: Mapped[Optional[str]] = mapped_column(String)
    reply_to_message_id: Mapped[Optional[str]] = mapped_column(String)
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column("metadata", JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class DurableActionHistory(Base):
    __tablename__ = "durable_action_history"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String)
    chat_id: Mapped[str] = mapped_column(String)
    action_type: Mapped[str] = mapped_column(String)
    target_type: Mapped[Optional[str]] = mapped_column(String)
    target_id: Mapped[Optional[str]] = mapped_column(String)
    idempotency_key: Mapped[str] = mapped_column(String, unique=True, index=True)
    status: Mapped[str] = mapped_column(String, index=True)
    before_snapshot: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON)
    after_snapshot: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON)
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column("metadata", JSON)
    error_summary: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class PendingClarification(Base):
    __tablename__ = "pending_clarifications"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String, index=True)
    chat_id: Mapped[str] = mapped_column(String, index=True)
    pending_intent: Mapped[str] = mapped_column(String)
    interrupt_type: Mapped[str] = mapped_column(String)
    resume_thread_id: Mapped[str] = mapped_column(String)
    original_text: Mapped[Optional[str]] = mapped_column(Text)
    extracted_task: Mapped[Optional[str]] = mapped_column(Text)
    extracted_company_or_person: Mapped[Optional[str]] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, index=True)  # pending / completed / cancelled / expired
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column("metadata", JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
