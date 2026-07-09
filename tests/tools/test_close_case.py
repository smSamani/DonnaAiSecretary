from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import Base, Contact, JobAlias, JobChunk, JobEvent, Reminder
from app.db.repositories import (
    ContactRepository,
    JobAliasRepository,
    JobEventRepository,
    JobRepository,
    ReminderRepository,
    SemanticChunkRepository,
)
from app.tools.close_case import (
    CloseCaseInput,
    CloseCaseTool,
    DeleteCaseInput,
    DeleteCaseTool,
)


@pytest_asyncio.fixture
async def session_factory(tmp_path):
    db_path = tmp_path / "close_case.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield factory
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


@pytest.mark.asyncio
async def test_close_case_sets_status_logs_event_and_is_idempotent(session_factory):
    async with session_factory() as session:
        async with session.begin():
            job = await JobRepository(session).create_job("Steel Door", "Engineer", status="applied")
            job_id = job.id

    tool = CloseCaseTool(session_factory)
    params = CloseCaseInput(
        user_id="u1",
        chat_id="c1",
        message_id="m1",
        job_id=str(job_id),
        status="closed",
    )

    out1 = await tool.execute(params)
    out2 = await tool.execute(params)

    assert out1.success
    assert out1.event_id is not None
    assert out2.success
    assert "Skipped duplicate close." in out2.warnings

    async with session_factory() as session:
        job = await JobRepository(session).get_job(job_id)
        assert job.status == "closed"
        events = (
            await session.execute(select(JobEvent).where(JobEvent.job_id == job_id))
        ).scalars().all()
        assert len(events) == 1
        assert events[0].event_type == "status_change"


@pytest.mark.asyncio
async def test_delete_case_removes_job_children_and_second_delete_is_safe(session_factory):
    async with session_factory() as session:
        async with session.begin():
            job_repo = JobRepository(session)
            job = await job_repo.create_job("Steel Door", "Engineer", status="applied")
            job_id = job.id
            await ContactRepository(session).create_contact(job_id, "Ada")
            await JobEventRepository(session).create_event(job_id, "note", "Initial note")
            await SemanticChunkRepository(session).create_chunk(job_id, "Steel Door context")
            await JobAliasRepository(session).create_alias(job_id, "steel door")
            reminder = await ReminderRepository(session).create_reminder(
                "Follow up",
                datetime(2026, 7, 10, tzinfo=timezone.utc),
                job_id=job_id,
            )
            reminder_id = reminder.id

    tool = DeleteCaseTool(session_factory)
    out1 = await tool.execute(
        DeleteCaseInput(user_id="u1", chat_id="c1", message_id="m1", job_id=str(job_id))
    )
    out2 = await tool.execute(
        DeleteCaseInput(user_id="u1", chat_id="c1", message_id="m2", job_id=str(job_id))
    )

    assert out1.success
    assert out1.deleted is True
    assert out2.success
    assert out2.deleted is False
    assert "Case already deleted." in out2.warnings

    async with session_factory() as session:
        assert await JobRepository(session).get_job(job_id) is None
        for model in (Contact, JobEvent, JobChunk, JobAlias):
            count = await session.scalar(
                select(func.count()).select_from(model).where(model.job_id == job_id)
            )
            assert count == 0
        reminder = await ReminderRepository(session).get_reminder(reminder_id)
        assert reminder is not None
        assert reminder.job_id is None
