import os
import tempfile
from uuid import UUID

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.models import Base, PendingClarification, Reminder
from app.graphs.donna_graph import create_donna_graph_test_harness


FIXED_NOW_LOCAL = "2026-07-07T09:00:00+01:00"
EXPECTED_TOMORROW = "2026-07-08"
NORMALIZED_GYM_TASK = "Go to the gym with Sasan"

LEAK_TERMS = (
    "Needs clarification",
    "missing_",
    "failed_tool",
    "internal_error",
    "Traceback",
    "agent:int:",
    "agent:rem:",
)


class TrackingSessionFactory:
    def __init__(self, wrapped):
        self.wrapped = wrapped
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.wrapped()


@pytest_asyncio.fixture
async def db_factory():
    tmp = tempfile.TemporaryDirectory()
    db_path = os.path.join(tmp.name, "donna-graph-persistence.db")
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    tracking = TrackingSessionFactory(factory)
    try:
        yield tracking, factory
    finally:
        await engine.dispose()
        tmp.cleanup()


def _harness(factory):
    return create_donna_graph_test_harness(
        now_local=FIXED_NOW_LOCAL,
        session_factory=factory,
        use_real_tools=True,
        persistent_state=True,
    )


async def _pending_rows(factory):
    async with factory() as session:
        result = await session.execute(select(PendingClarification).order_by(PendingClarification.created_at.asc()))
        return result.scalars().all()


async def _reminder_count(factory):
    async with factory() as session:
        result = await session.execute(select(func.count()).select_from(Reminder))
        return result.scalar_one()


async def _reminders(factory):
    async with factory() as session:
        result = await session.execute(select(Reminder).order_by(Reminder.created_at.asc(), Reminder.id.asc()))
        return result.scalars().all()


def _assert_no_leaks(*texts):
    for text in texts:
        for term in LEAK_TERMS:
            assert term not in text


@pytest.mark.asyncio
async def test_pending_reminder_state_survives_separate_requests_and_confirm_is_idempotent(db_factory):
    tracking, factory = db_factory

    first = await _harness(tracking).handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-1",
        text="mishe farda yadam bendazi ke ba sasan beram bashgah",
    )

    workflow_id = first.pending_workflow["workflow_id"]
    assert first.pending_workflow["normalized_task"] == NORMALIZED_GYM_TASK
    assert "what time" in first.final_response.lower()

    rows_after_first = await _pending_rows(factory)
    assert len(rows_after_first) == 1
    assert rows_after_first[0].resume_thread_id == workflow_id
    assert rows_after_first[0].status == "pending"
    assert rows_after_first[0].metadata_json["donna_graph"] is True

    second = await _harness(tracking).handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-2",
        text="11:30 sobh",
    )

    assert second.pending_workflow["workflow_id"] == workflow_id
    assert second.state["normalized_datetime_local"].startswith(f"{EXPECTED_TOMORROW}T11:30")
    assert second.state["approval_required"] is True
    assert "what time" not in second.final_response.lower()

    confirmed = await _harness(tracking).handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="confirm-1",
        callback_action="confirm",
        callback_payload={"workflow_id": workflow_id},
    )

    assert confirmed.created_reminders[0]["task"] == NORMALIZED_GYM_TASK
    assert "Reminder set" in confirmed.final_response
    assert await _reminder_count(factory) == 1

    rows_after_confirm = await _pending_rows(factory)
    assert rows_after_confirm[0].status == "completed"
    assert rows_after_confirm[0].metadata_json["workflow_status"] == "completed"
    assert rows_after_confirm[0].metadata_json["created_reminders"][0]["task"] == NORMALIZED_GYM_TASK

    duplicate = await _harness(tracking).handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="confirm-1",
        callback_action="confirm",
        callback_payload={"workflow_id": workflow_id},
    )

    assert "already set" in duplicate.final_response.lower()
    assert await _reminder_count(factory) == 1
    _assert_no_leaks(first.final_response, second.final_response, confirmed.final_response, duplicate.final_response)
    assert tracking.calls >= 4


@pytest.mark.asyncio
async def test_cancel_resumes_persisted_pending_state_without_creating_reminder(db_factory):
    tracking, factory = db_factory

    first = await _harness(tracking).handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cancel-msg-1",
        text="mishe farda yadam bendazi ke ba sasan beram bashgah",
    )
    workflow_id = first.pending_workflow["workflow_id"]

    cancelled = await _harness(tracking).handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cancel-cb-1",
        callback_action="cancel",
        callback_payload={"workflow_id": workflow_id},
    )

    assert cancelled.final_response == "Done — I won’t set that reminder."
    assert await _reminder_count(factory) == 0

    rows = await _pending_rows(factory)
    assert rows[0].status == "cancelled"
    assert rows[0].metadata_json["workflow_status"] == "cancelled"

    confirm_after_cancel = await _harness(tracking).handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="confirm-after-cancel",
        callback_action="confirm",
        callback_payload={"workflow_id": workflow_id},
    )

    assert confirm_after_cancel.final_response == "Done — I won’t set that reminder."
    assert await _reminder_count(factory) == 0
    _assert_no_leaks(cancelled.final_response, confirm_after_cancel.final_response)


@pytest.mark.asyncio
async def test_reminder_action_updates_persisted_reminder_from_separate_session(db_factory):
    tracking, factory = db_factory

    seeded = await _harness(tracking).seed_reminder(
        user_id="user-1",
        chat_id="chat-1",
        task="Call Steel Door",
        reminder_at_local=f"{EXPECTED_TOMORROW}T10:00:00+01:00",
    )

    done = await _harness(tracking).handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="done-cb-1",
        callback_action="mark_done",
        callback_payload={"reminder_id": seeded["id"]},
    )

    assert done.reminder_status == "done"
    assert "completed" in done.final_response.lower()

    async with factory() as session:
        row = await session.get(Reminder, UUID(seeded["id"]))
        assert row.status == "done"

    duplicate_done = await _harness(tracking).handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="done-cb-1",
        callback_action="mark_done",
        callback_payload={"reminder_id": seeded["id"]},
    )

    assert "already done" in duplicate_done.final_response.lower()
    assert len(await _reminders(factory)) == 1
    _assert_no_leaks(done.final_response, duplicate_done.final_response)
