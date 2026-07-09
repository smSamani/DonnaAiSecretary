import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import Base
from app.db.repositories import JobRepository, ReminderRepository
from app.tools.list_inventory import (
    ListOpenApplicationsInput,
    ListOpenApplicationsTool,
    ListRemindersInput,
    ListRemindersTool,
)


class RecordingSessionFactory:
    def __init__(self, wrapped):
        self._wrapped = wrapped
        self.session_ids = []

    def __call__(self):
        session = self._wrapped()
        self.session_ids.append(id(session))
        return session


@pytest.mark.asyncio
async def test_inventory_tools_open_independent_sessions_for_concurrent_requests(tmp_path):
    db_path = tmp_path / "request_scoped_sessions.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    try:
        async with session_factory() as session:
            async with session.begin():
                job_repo = JobRepository(session)
                reminder_repo = ReminderRepository(session)
                await job_repo.create_job("Steel Door", "Engineer", status="Applied")
                await reminder_repo.create_reminder(
                    "Follow up",
                    datetime.now(timezone.utc) + timedelta(days=1),
                )

        recording_factory = RecordingSessionFactory(session_factory)
        applications_tool = ListOpenApplicationsTool(recording_factory)
        reminders_tool = ListRemindersTool(recording_factory)

        applications_out, reminders_out = await asyncio.gather(
            applications_tool.execute(ListOpenApplicationsInput(user_id="u1")),
            reminders_tool.execute(ListRemindersInput(user_id="u1")),
        )

        assert applications_out.success
        assert reminders_out.success
        assert len(recording_factory.session_ids) == 2
        assert len(set(recording_factory.session_ids)) == 2
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()
