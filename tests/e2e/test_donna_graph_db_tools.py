import os
import tempfile
from uuid import UUID

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.models import Base, DurableActionHistory, Job, JobEvent, RawInput, Reminder
from app.graphs.donna_graph import create_donna_graph_test_harness


FIXED_NOW_LOCAL = "2026-07-07T09:00:00+01:00"
EXPECTED_TOMORROW = "2026-07-08"
NORMALIZED_GYM_TASK = "Go to the gym with Sasan"


class TrackingSessionFactory:
    def __init__(self, wrapped):
        self.wrapped = wrapped
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.wrapped()


@pytest_asyncio.fixture
async def db_harness():
    tmp = tempfile.TemporaryDirectory()
    db_path = os.path.join(tmp.name, "donna-graph-tools.db")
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

    tracking_factory = TrackingSessionFactory(factory)
    harness = create_donna_graph_test_harness(
        now_local=FIXED_NOW_LOCAL,
        session_factory=tracking_factory,
        use_real_tools=True,
    )

    try:
        yield harness, tracking_factory, factory
    finally:
        await engine.dispose()
        tmp.cleanup()


async def _reminders(factory):
    async with factory() as session:
        result = await session.execute(select(Reminder).order_by(Reminder.created_at.asc(), Reminder.id.asc()))
        return result.scalars().all()


async def _action_history(factory, action_type=None):
    async with factory() as session:
        stmt = select(DurableActionHistory)
        if action_type:
            stmt = stmt.where(DurableActionHistory.action_type == action_type)
        result = await session.execute(stmt)
        return result.scalars().all()


@pytest.mark.asyncio
async def test_db_backed_reminder_create_flow_is_normalized_and_idempotent(db_harness):
    harness, tracking_factory, factory = db_harness

    first = await harness.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-1",
        text="mishe farda yadam bendazi ke ba sasan beram bashgah",
    )
    pending = first.pending_workflow
    assert pending
    assert pending["normalized_task"] == NORMALIZED_GYM_TASK

    second = await harness.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-2",
        text="11:30 sobh",
    )
    workflow_id = second.pending_workflow["workflow_id"]
    assert second.state["approval_required"] is True

    confirmed = await harness.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cb-confirm",
        callback_action="confirm",
        callback_payload={"workflow_id": workflow_id},
    )

    assert confirmed.state["action_type"] == "create_reminder"
    assert confirmed.tool_calls[0]["name"] == "create_reminder"
    assert confirmed.state["observations"][0]["tool"] == "create_reminder"
    assert confirmed.created_reminders[0]["task"] == NORMALIZED_GYM_TASK
    assert "Reminder set" in confirmed.final_response

    reminders = await _reminders(factory)
    assert len(reminders) == 1
    assert reminders[0].task == NORMALIZED_GYM_TASK
    assert reminders[0].reminder_at.isoformat().startswith(f"{EXPECTED_TOMORROW}T11:30")

    actions = await _action_history(factory, "create_reminder")
    assert len(actions) == 1
    assert actions[0].user_id == "user-1"
    assert actions[0].chat_id == "chat-1"
    assert actions[0].status == "succeeded"

    duplicate = await harness.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cb-confirm",
        callback_action="confirm",
        callback_payload={"workflow_id": workflow_id},
    )

    assert "already set" in duplicate.final_response.lower()
    reminders_after_duplicate = await _reminders(factory)
    assert len(reminders_after_duplicate) == 1
    assert tracking_factory.calls >= 1


@pytest.mark.asyncio
async def test_db_backed_reminder_actions_are_persisted_and_cross_state_safe(db_harness):
    harness, tracking_factory, factory = db_harness

    done_seed = await harness.seed_reminder(
        user_id="user-1",
        chat_id="chat-1",
        task="Call Steel Door",
        reminder_at_local=f"{EXPECTED_TOMORROW}T10:00:00+01:00",
    )
    cancel_seed = await harness.seed_reminder(
        user_id="user-1",
        chat_id="chat-1",
        task="Cancel Steel Door follow-up",
        reminder_at_local=f"{EXPECTED_TOMORROW}T11:00:00+01:00",
    )

    done = await harness.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="done-callback",
        callback_action="mark_done",
        callback_payload={"reminder_id": done_seed["id"]},
    )
    duplicate_done = await harness.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="done-callback",
        callback_action="mark_done",
        callback_payload={"reminder_id": done_seed["id"]},
    )
    cancel_after_done = await harness.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cancel-after-done",
        callback_action="cancel_reminder",
        callback_payload={"reminder_id": done_seed["id"]},
    )

    cancel = await harness.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cancel-callback",
        callback_action="cancel_reminder",
        callback_payload={"reminder_id": cancel_seed["id"]},
    )
    duplicate_cancel = await harness.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cancel-callback",
        callback_action="cancel_reminder",
        callback_payload={"reminder_id": cancel_seed["id"]},
    )
    done_after_cancel = await harness.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="done-after-cancel",
        callback_action="mark_done",
        callback_payload={"reminder_id": cancel_seed["id"]},
    )

    assert done.reminder_status == "done"
    assert duplicate_done.reminder_status == "done"
    assert "already done" in duplicate_done.final_response.lower()
    assert "won’t cancel" in cancel_after_done.final_response.lower()

    assert cancel.reminder_status == "cancelled"
    assert duplicate_cancel.reminder_status == "cancelled"
    assert "already cancelled" in duplicate_cancel.final_response.lower()
    assert "won’t mark it done" in done_after_cancel.final_response.lower()

    async with factory() as session:
        done_row = await session.get(Reminder, UUID(done_seed["id"]))
        cancel_row = await session.get(Reminder, UUID(cancel_seed["id"]))
        assert done_row.status == "done"
        assert cancel_row.status == "cancelled"

    actions = await _action_history(factory)
    action_types = {action.action_type for action in actions}
    assert "reminder_mark_done" in action_types
    assert "reminder_cancel" in action_types
    assert tracking_factory.calls >= 4


@pytest.mark.asyncio
async def test_db_backed_save_note_and_read_memory_use_controlled_tools(db_harness):
    harness, tracking_factory, factory = db_harness

    saved = await harness.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="save-note-1",
        text="Save this note for Steel Door: Sarah said they may have an analyst role next month.",
    )

    assert saved.state["action_type"] == "save_note"
    assert saved.state["normalized_company"] == "Steel Door"
    assert "sarah said they may have an analyst role next month" in saved.state["normalized_note"].lower()
    assert saved.tool_calls[0]["name"] == "save_note"
    assert saved.state["observations"][0]["tool"] == "save_note"
    assert "Saved that note for Steel Door" in saved.final_response

    async with factory() as session:
        jobs = (await session.execute(select(Job).where(Job.company_name == "Steel Door"))).scalars().all()
        raw_inputs = (await session.execute(select(RawInput))).scalars().all()
        events = (await session.execute(select(JobEvent))).scalars().all()
        assert len(jobs) == 1
        assert jobs[0].role_title == "Analyst"
        assert len(raw_inputs) == 1
        assert "Sarah said" in raw_inputs[0].content
        assert len(events) == 1
        assert "Sarah said" in events[0].content

    read = await harness.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="read-memory-1",
        text="What do we know about Steel Door?",
    )

    assert read.state["action_type"] == "read_memory"
    assert read.state["normalized_company"] == "Steel Door"
    assert read.tool_calls[0]["name"] == "read_memory"
    assert read.state["observations"][0]["tool"] == "read_memory"
    assert "Steel Door" in read.final_response
    assert "Analyst" in read.final_response
    assert tracking_factory.calls >= 2


@pytest.mark.asyncio
async def test_db_backed_list_inventory_uses_graph_owned_tool(db_harness):
    harness, tracking_factory, factory = db_harness

    async with factory() as session:
        async with session.begin():
            session.add(Job(company_name="Steel Door", role_title="Analyst", status="Applied"))
            session.add(Job(company_name="Closed Corp", role_title="Engineer", status="Rejected"))

    result = await harness.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="list-inventory-1",
        text="show my open applications",
    )

    assert result.state["action_type"] == "list_inventory"
    assert result.tool_calls[0]["name"] == "list_inventory"
    assert result.state["observations"][0]["tool"] == "list_inventory"
    assert result.state["tool_result"]["jobs"][0]["company"] == "Steel Door"
    assert "Steel Door" in result.final_response
    assert "Closed Corp" not in result.final_response
    assert tracking_factory.calls >= 1
