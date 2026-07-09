import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.agent.jobhunter_agent import JobHunterAgent
from app.agent.request import AgentRequest
from app.ai.extraction import ApplicationExtraction
from app.db.models import Base, DurableActionHistory, Job, Reminder
from app.db.repositories import JobRepository, ReminderRepository
from app.graphs.read_memory_graph import create_read_memory_graph
from app.graphs.save_note_graph import create_save_note_graph
from app.graphs.workflow_runner import WorkflowRunner
from app.memory.context_resolver import ContextResolution
from app.tools.create_reminder import CreateReminderInput, CreateReminderTool
from app.tools.read_application_memory import ReadApplicationMemoryTool
from app.tools.reminder_actions import ReminderActionInput, ReminderActionTool
from app.tools.save_application_note import SaveApplicationNoteInput, SaveApplicationNoteTool


class RecordingSessionFactory:
    def __init__(self, wrapped):
        self._wrapped = wrapped
        self.session_ids = []

    def __call__(self):
        session = self._wrapped()
        self.session_ids.append(id(session))
        return session


@pytest_asyncio.fixture
async def db(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'concurrency.db'}", echo=False)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield factory
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


def save_input(user_id, chat_id, message_id, company, role="Engineer"):
    return SaveApplicationNoteInput(
        user_id=user_id,
        chat_id=chat_id,
        message_id=message_id,
        raw_text=f"{company} {role}",
        extraction=ApplicationExtraction(
            company_name=company,
            confidence=1.0,
            role_title=role,
        ),
        resolved_context=ContextResolution(
            company=company,
            source="explicit",
            needs_clarification=False,
        ),
    )


async def companies(factory):
    async with factory() as session:
        rows = await session.execute(select(Job.company_name).order_by(Job.company_name))
        return rows.scalars().all()


@pytest.mark.asyncio
async def test_two_save_note_requests_at_same_time_use_independent_sessions(db):
    recording_factory = RecordingSessionFactory(db)
    tool = SaveApplicationNoteTool(recording_factory)

    out1, out2 = await asyncio.gather(
        tool.execute(save_input("u1", "c1", "m1", "Steel Door")),
        tool.execute(save_input("u2", "c2", "m2", "Driving Test")),
    )

    assert out1.success
    assert out2.success
    assert await companies(db) == ["Driving Test", "Steel Door"]
    assert len(recording_factory.session_ids) == 2
    assert len(set(recording_factory.session_ids)) == 2


@pytest.mark.asyncio
async def test_two_create_reminder_requests_at_same_time(db):
    tool = CreateReminderTool(db)

    out1, out2 = await asyncio.gather(
        tool.execute(
            CreateReminderInput(
                user_id="u1",
                chat_id="c1",
                message_id="m1",
                task="Call Steel Door",
                time_text="2026-07-07T10:00:00+00:00",
            )
        ),
        tool.execute(
            CreateReminderInput(
                user_id="u2",
                chat_id="c2",
                message_id="m2",
                task="Email Driving Test",
                time_text="2026-07-07T11:00:00+00:00",
            )
        ),
    )

    assert out1.success
    assert out2.success
    async with db() as session:
        rows = await session.execute(select(Reminder.task).order_by(Reminder.task))
        assert rows.scalars().all() == ["Call Steel Door", "Email Driving Test"]


@pytest.mark.asyncio
async def test_save_note_and_read_memory_in_parallel(db):
    save_tool = SaveApplicationNoteTool(db)
    read_tool = ReadApplicationMemoryTool(db)
    await save_tool.execute(save_input("u1", "c1", "seed", "Steel Door"))

    save_out, read_out = await asyncio.gather(
        save_tool.execute(save_input("u1", "c1", "m2", "Driving Test")),
        read_tool.execute(
            SimpleNamespace(
                user_id="u1",
                chat_id="c1",
                question="What do we know about Steel Door?",
                target_company_hint="Steel Door",
                target_role_hint=None,
                resolved_context=ContextResolution(company="Steel Door", source="explicit"),
                include_semantic=False,
                limit=10,
            )
        ),
    )

    assert save_out.success
    assert read_out.success
    assert read_out.company_name == "Steel Door"
    assert await companies(db) == ["Driving Test", "Steel Door"]


@pytest.mark.asyncio
async def test_reminder_create_and_reminder_action_in_parallel(db):
    async with db() as session:
        async with session.begin():
            existing = await ReminderRepository(session).create_reminder(
                task="Existing callback",
                reminder_at=datetime.now(timezone.utc) + timedelta(days=1),
            )

    create_tool = CreateReminderTool(db)
    action_tool = ReminderActionTool(db)

    create_out, action_out = await asyncio.gather(
        create_tool.execute(
            CreateReminderInput(
                user_id="u1",
                chat_id="c1",
                message_id="create",
                task="New reminder",
                time_text="2026-07-08T10:00:00+00:00",
            )
        ),
        action_tool.execute(
            ReminderActionInput(
                user_id="u1",
                chat_id="c1",
                message_id="done",
                action_type="mark_done",
                callback_reminder_id=str(existing.id),
            )
        ),
    )

    assert create_out.success
    assert action_out.success
    async with db() as session:
        done = await ReminderRepository(session).get_reminder(existing.id)
        rows = await session.execute(select(Reminder.task).order_by(Reminder.task))
        assert done.status == "done"
        assert rows.scalars().all() == ["Existing callback", "New reminder"]


@pytest.mark.asyncio
async def test_duplicate_callback_while_first_action_is_still_running_is_safe(db):
    async with db() as session:
        async with session.begin():
            reminder = await ReminderRepository(session).create_reminder(
                task="Duplicate callback",
                reminder_at=datetime.now(timezone.utc) + timedelta(days=1),
            )

    tool = ReminderActionTool(db)
    params = ReminderActionInput(
        user_id="u1",
        chat_id="c1",
        message_id="same-callback",
        action_type="mark_done",
        callback_reminder_id=str(reminder.id),
    )

    out1, out2 = await asyncio.gather(tool.execute(params), tool.execute(params))

    assert out1.success
    assert out2.success
    async with db() as session:
        updated = await ReminderRepository(session).get_reminder(reminder.id)
        history = await session.execute(select(DurableActionHistory).where(DurableActionHistory.target_id == str(reminder.id)))
        assert updated.status == "done"
        assert len(history.scalars().all()) == 1


@pytest.mark.asyncio
async def test_one_failed_request_does_not_poison_another_request_session(db):
    save_tool = SaveApplicationNoteTool(db)
    reminder_tool = CreateReminderTool(db)

    bad_out, good_out = await asyncio.gather(
        reminder_tool.execute(
            CreateReminderInput(
                user_id="u1",
                chat_id="c1",
                message_id="bad",
                task="Bad reminder",
                time_text="not a time",
            )
        ),
        save_tool.execute(save_input("u2", "c2", "good", "Healthy Company")),
    )

    assert not bad_out.success
    assert bad_out.needs_user_input
    assert good_out.success
    assert await companies(db) == ["Healthy Company"]


@pytest.mark.asyncio
async def test_two_different_users_do_not_leak_active_context(db):
    save_tool = SaveApplicationNoteTool(db)
    graph = create_save_note_graph(save_tool)
    runner = WorkflowRunner(graph)

    state1 = {
        "user_id": "u1",
        "chat_id": "c1",
        "message_id": "m1",
        "text": "note",
        "memory_snapshot": {"active_company": "User One Corp"},
        "tool_input": {},
    }
    state2 = {
        "user_id": "u2",
        "chat_id": "c2",
        "message_id": "m2",
        "text": "note",
        "memory_snapshot": {"active_company": "User Two Corp"},
        "tool_input": {},
    }

    out1, out2 = await asyncio.gather(runner.start(state1), runner.start(state2))

    assert out1[2]["resolved_context"]["company"] == "User One Corp"
    assert out2[2]["resolved_context"]["company"] == "User Two Corp"
    assert await companies(db) == ["User One Corp", "User Two Corp"]


@pytest.mark.asyncio
async def test_same_user_different_explicit_companies_beat_active_context(db):
    save_tool = SaveApplicationNoteTool(db)
    graph = create_save_note_graph(save_tool)
    runner = WorkflowRunner(graph)

    state1 = {
        "user_id": "u1",
        "chat_id": "c1",
        "message_id": "m1",
        "text": "note",
        "memory_snapshot": {"active_company": "Steel Door"},
        "tool_input": {"company_name": "Driving Test"},
    }
    state2 = {
        "user_id": "u1",
        "chat_id": "c1",
        "message_id": "m2",
        "text": "note",
        "memory_snapshot": {"active_company": "Steel Door"},
        "tool_input": {"company_name": "Meta"},
    }

    out1, out2 = await asyncio.gather(runner.start(state1), runner.start(state2))

    assert out1[2]["resolved_context"]["company"] == "Driving Test"
    assert out2[2]["resolved_context"]["company"] == "Meta"
    assert await companies(db) == ["Driving Test", "Meta"]


class FakeRouter:
    def __init__(self, intent, confidence):
        self.intent = intent
        self.confidence = confidence

    async def route_async(self, text):
        return SimpleNamespace(intent=self.intent, confidence=self.confidence)


class CountingRunner:
    def __init__(self):
        self.calls = 0

    async def start(self, state):
        self.calls += 1
        return "completed", "thread", {"resolved_context": {"company": "Should Not Run"}}


@pytest.mark.asyncio
async def test_concurrent_unsupported_and_low_confidence_requests_do_not_call_tools():
    unsupported_runner = CountingRunner()
    low_confidence_runner = CountingRunner()
    unsupported_agent = JobHunterAgent(
        save_note_runner=unsupported_runner,
        router=FakeRouter("hack_database", 0.99),
        use_donna_graph=False,
    )
    low_confidence_agent = JobHunterAgent(
        save_note_runner=low_confidence_runner,
        router=FakeRouter("save_note", 0.1),
        use_donna_graph=False,
    )

    unsupported_result, low_confidence_result = await asyncio.gather(
        unsupported_agent.handle(AgentRequest("u1", "c1", "m1", "hack database")),
        low_confidence_agent.handle(AgentRequest("u2", "c2", "m2", "that")),
    )

    assert unsupported_result.metadata["intent"] == "unsupported"
    assert low_confidence_result.metadata["needs_clarification"] is True
    assert unsupported_runner.calls == 0
    assert low_confidence_runner.calls == 0
