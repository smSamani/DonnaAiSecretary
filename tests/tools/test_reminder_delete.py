import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import Base
from app.db.repositories import ReminderRepository
from app.tools.reminder_actions import ReminderActionInput, ReminderActionTool


@pytest_asyncio.fixture
async def session_factory(tmp_path):
    db_path = tmp_path / "reminder_delete.db"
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
async def test_reminder_delete_removes_row_is_idempotent_and_missing_is_safe(session_factory):
    async with session_factory() as session:
        async with session.begin():
            reminder = await ReminderRepository(session).create_reminder(
                "Call recruiter",
                datetime(2026, 7, 9, tzinfo=timezone.utc),
            )
            reminder_id = reminder.id

    tool = ReminderActionTool(session_factory)
    params = ReminderActionInput(
        user_id="u1",
        chat_id="c1",
        message_id="m1",
        action_type="delete",
        callback_reminder_id=str(reminder_id),
    )

    out1 = await tool.execute(params)
    out2 = await tool.execute(params)
    missing_out = await tool.execute(
        ReminderActionInput(
            user_id="u1",
            chat_id="c1",
            message_id="m2",
            action_type="delete",
            callback_reminder_id=str(uuid.uuid4()),
        )
    )

    assert out1.success
    assert out1.action_performed == "delete"
    assert out2.success
    assert "Skipped duplicate action." in out2.warnings
    assert missing_out.success
    assert missing_out.action_performed == "delete"
    assert "Reminder already deleted." in missing_out.warnings

    async with session_factory() as session:
        assert await ReminderRepository(session).get_reminder(reminder_id) is None
