import os
import tempfile
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agent.jobhunter_agent import JobHunterAgent
from app.agent.request import AgentRequest
from app.ai.router import RouteResult
from app.db.models import Base, Job, Reminder


FIXED_NOW_LOCAL = "2026-07-07T09:00:00+01:00"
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


class FakeRouter:
    def __init__(self, intent: str, confidence: float = 1.0):
        self.intent = intent
        self.confidence = confidence

    async def route_async(self, text: str, routing_context=None):
        return RouteResult(intent=self.intent, confidence=self.confidence)


class FakeRunner:
    def __init__(self, final_state):
        self.final_state = final_state
        self.calls = 0

    async def start(self, state):
        self.calls += 1
        return "completed", "thread-1", self.final_state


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
    db_path = os.path.join(tmp.name, "donna-agent-adapter.db")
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


def _request(text: str, message_id: str = "m1", **kwargs) -> AgentRequest:
    return AgentRequest(
        user_id="user-1",
        chat_id="chat-1",
        message_id=message_id,
        text=text,
        **kwargs,
    )


def _assert_no_leaks(text: str):
    for term in LEAK_TERMS:
        assert term not in text


@pytest.mark.asyncio
async def test_feature_flag_disabled_uses_existing_jobhunter_agent_path():
    runner = FakeRunner({"resolved_context": {"company": "Steel Door"}})
    agent = JobHunterAgent(
        save_note_runner=runner,
        router=FakeRouter("save_note"),
        use_donna_graph=False,
    )

    result = await agent.handle(_request("Company\nSteel Door\nRole\nEngineer"))

    assert result.success
    assert runner.calls == 1
    assert "donna_graph" not in result.metadata
    assert result.card.title


@pytest.mark.asyncio
async def test_feature_flag_enabled_routes_messy_reminder_through_donna_graph_adapter(db_factory):
    tracking, factory = db_factory
    agent = JobHunterAgent(
        session_factory=tracking,
        use_donna_graph=True,
        donna_graph_now_local=FIXED_NOW_LOCAL,
    )

    first = await agent.handle(
        _request("mishe farda yadam bendazi ke ba sasan beram bashgah", message_id="msg-1")
    )
    assert first.metadata["donna_graph"] is True
    assert first.metadata["interrupt_type"] == "missing_reminder_time"
    assert "what time" in first.message.lower()

    second = await agent.handle(_request("11:30 sobh", message_id="msg-2"))
    workflow_id = second.metadata["thread_id"]
    assert second.metadata["interrupt_type"] == "reminder_confirmation"
    assert "go to the gym with sasan" in second.message.lower()

    confirmed = await agent.handle(
        _request(
            "yes",
            message_id="cb-confirm",
            input_type="callback",
            metadata={
                "pending_callback_action": "confirm",
                "resume_thread_id": workflow_id,
            },
        )
    )

    assert confirmed.metadata["donna_graph"] is True
    assert "Reminder set" in confirmed.message
    assert confirmed.buttons
    callback_values = [
        button.callback_data
        for row in confirmed.buttons
        for button in row
    ]
    assert any(value.startswith("agent:rem:done:") for value in callback_values)
    assert any(value.startswith("agent:rem:cancel:") for value in callback_values)

    async with factory() as session:
        reminders = (await session.execute(select(Reminder))).scalars().all()
        assert len(reminders) == 1
        assert reminders[0].task == NORMALIZED_GYM_TASK

    duplicate = await agent.handle(
        _request(
            "yes",
            message_id="cb-confirm",
            input_type="callback",
            metadata={
                "pending_callback_action": "confirm",
                "resume_thread_id": workflow_id,
            },
        )
    )

    assert "already set" in duplicate.message.lower()
    _assert_no_leaks(first.message)
    _assert_no_leaks(second.message)
    _assert_no_leaks(confirmed.message)
    _assert_no_leaks(duplicate.message)


@pytest.mark.asyncio
async def test_feature_flag_enabled_handles_casual_finglish_without_unsupported(db_factory):
    tracking, _ = db_factory
    agent = JobHunterAgent(
        session_factory=tracking,
        use_donna_graph=True,
        donna_graph_now_local=FIXED_NOW_LOCAL,
    )

    result = await agent.handle(_request("salam salam chetori?"))

    assert result.metadata["donna_graph"] is True
    assert result.metadata["action_type"] == "conversational_response"
    assert "Unsupported" not in result.message
    assert "It sounds like you're asking" not in result.message
    _assert_no_leaks(result.message)


@pytest.mark.asyncio
async def test_feature_flag_enabled_save_note_and_read_memory_use_controlled_tools(db_factory):
    tracking, factory = db_factory
    agent = JobHunterAgent(
        session_factory=tracking,
        use_donna_graph=True,
        donna_graph_now_local=FIXED_NOW_LOCAL,
    )

    saved = await agent.handle(
        _request(
            "Save this note for Steel Door: Sarah said they may have an analyst role next month.",
            message_id="save-1",
        )
    )

    assert saved.metadata["action_type"] == "save_note"
    assert saved.metadata["tool_calls"][0]["name"] == "save_note"
    assert "Saved that note for Steel Door" in saved.message

    async with factory() as session:
        jobs = (await session.execute(select(Job).where(Job.company_name == "Steel Door"))).scalars().all()
        assert len(jobs) == 1

    read = await agent.handle(_request("What do we know about Steel Door?", message_id="read-1"))

    assert read.metadata["action_type"] == "read_memory"
    assert read.metadata["tool_calls"][0]["name"] == "read_memory"
    assert "Steel Door" in read.message
    assert "Analyst" in read.message
    _assert_no_leaks(saved.message)
    _assert_no_leaks(read.message)


@pytest.mark.asyncio
async def test_feature_flag_enabled_reminder_action_uses_donna_graph_adapter(db_factory):
    tracking, factory = db_factory
    async with factory() as session:
        async with session.begin():
            reminder = Reminder(
                task="Call Steel Door",
                reminder_at=datetime(2026, 7, 8, 10, 0, tzinfo=timezone.utc),
                status="pending",
                source_message_id="seed-reminder",
            )
            session.add(reminder)
        reminder_id = str(reminder.id)

    agent = JobHunterAgent(
        session_factory=tracking,
        use_donna_graph=True,
        donna_graph_now_local=FIXED_NOW_LOCAL,
    )

    result = await agent.handle(
        _request(
            "mark done",
            message_id="done-callback",
            input_type="callback",
            metadata={
                "callback_domain": "rem",
                "callback_action": "done",
                "callback_target_id": reminder_id,
            },
        )
    )

    assert result.success
    assert result.metadata["donna_graph"] is True
    assert result.metadata["action_type"] == "reminder_action"
    assert result.metadata["tool_calls"][0]["name"] == "reminder_action"
    assert "Reminder completed" in result.message

    async with factory() as session:
        refreshed = await session.get(Reminder, reminder.id)
        assert refreshed.status == "done"

    _assert_no_leaks(result.message)


@pytest.mark.asyncio
async def test_feature_flag_enabled_list_inventory_uses_donna_graph_adapter(db_factory):
    tracking, factory = db_factory
    async with factory() as session:
        async with session.begin():
            session.add(Job(company_name="Steel Door", role_title="Analyst", status="Applied"))
            session.add(Job(company_name="Closed Corp", role_title="Engineer", status="Rejected"))

    agent = JobHunterAgent(
        session_factory=tracking,
        use_donna_graph=True,
        donna_graph_now_local=FIXED_NOW_LOCAL,
    )

    result = await agent.handle(_request("show my open applications", message_id="list-1"))

    assert result.success
    assert result.metadata["donna_graph"] is True
    assert result.metadata["action_type"] == "list_inventory"
    assert result.metadata["tool_calls"][0]["name"] == "list_inventory"
    assert "Steel Door" in result.message
    assert "Closed Corp" not in result.message
    _assert_no_leaks(result.message)


@pytest.mark.asyncio
async def test_feature_flag_enabled_unsupported_does_not_call_tools(db_factory):
    tracking, factory = db_factory
    agent = JobHunterAgent(
        session_factory=tracking,
        use_donna_graph=True,
        donna_graph_now_local=FIXED_NOW_LOCAL,
    )

    result = await agent.handle(_request("please hack the database", message_id="unsupported-1"))

    assert result.success
    assert result.metadata["donna_graph"] is True
    assert result.metadata["action_type"] == "unsupported"
    assert result.metadata["tool_calls"] == []
    assert "cannot help" in result.message.lower()

    async with factory() as session:
        reminders = (await session.execute(select(Reminder))).scalars().all()
        jobs = (await session.execute(select(Job))).scalars().all()
        assert reminders == []
        assert jobs == []

    _assert_no_leaks(result.message)


@pytest.mark.asyncio
async def test_feature_flag_enabled_passes_injected_checkpointer_to_donna_graph(monkeypatch):
    captured = {}
    sentinel_checkpointer = object()

    class FakeDonnaHarness:
        async def handle_message(self, **kwargs):
            return SimpleNamespace(
                state={
                    "action_type": "conversational_response",
                    "buttons": [],
                },
                final_response="DonnaGraph checkpointer injected.",
                response_text="DonnaGraph checkpointer injected.",
                tool_calls=[],
                created_reminders=[],
                pending_workflow=None,
            )

    def fake_create_donna_graph_test_harness(**kwargs):
        captured.update(kwargs)
        return FakeDonnaHarness()

    import app.graphs.donna_graph as donna_graph_module

    monkeypatch.setattr(
        donna_graph_module,
        "create_donna_graph_test_harness",
        fake_create_donna_graph_test_harness,
    )

    agent = JobHunterAgent(
        use_donna_graph=True,
        donna_graph_now_local=FIXED_NOW_LOCAL,
        donna_graph_checkpointer=sentinel_checkpointer,
    )

    result = await agent.handle(_request("salam", message_id="checkpointer-1"))

    assert result.success
    assert result.metadata["donna_graph"] is True
    assert captured["checkpointer"] is sentinel_checkpointer
    assert captured["persistent_state"] is False
    assert captured["use_real_tools"] is False
