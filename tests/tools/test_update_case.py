from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import Base, JobChunk, JobEvent
from app.db.repositories import JobRepository
from app.tools.update_case import UpdateCaseInput, UpdateCaseTool


@pytest_asyncio.fixture
async def session_factory(tmp_path):
    db_path = tmp_path / "update_case.db"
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


async def _event_count(session, job_id):
    result = await session.execute(
        select(func.count()).select_from(JobEvent).where(JobEvent.job_id == job_id)
    )
    return result.scalar_one()


@pytest.mark.asyncio
async def test_update_case_creates_event_applies_allowlisted_updates_and_is_idempotent(session_factory):
    async with session_factory() as session:
        async with session.begin():
            job = await JobRepository(session).create_job(
                "Steel Door",
                "Analyst",
                status="applied",
            )
            job_id = job.id

    tool = UpdateCaseTool(session_factory)
    params = UpdateCaseInput(
        user_id="u1",
        chat_id="c1",
        message_id="m1",
        job_id=str(job_id),
        event_type="follow_up_email",
        summary="Sent follow-up email.",
        content="I emailed Steel Door to follow up.",
        job_field_updates={
            "status": "followed_up",
            "last_contacted_at": datetime(2026, 7, 9, tzinfo=timezone.utc),
            "role_title": "Should Not Change",
        },
    )

    out1 = await tool.execute(params)
    out2 = await tool.execute(params)

    assert out1.success
    assert out1.event_id is not None
    assert out1.applied_updates["status"] == "followed_up"
    assert any("role_title" in warning for warning in out1.warnings)
    assert out2.success
    assert "Skipped duplicate update." in out2.warnings

    async with session_factory() as session:
        job = await JobRepository(session).get_job(job_id)
        assert job.status == "followed_up"
        assert job.role_title == "Analyst"
        assert await _event_count(session, job_id) == 1
        chunk_count = await session.scalar(
            select(func.count()).select_from(JobChunk).where(JobChunk.job_id == job_id)
        )
        assert chunk_count == 1
