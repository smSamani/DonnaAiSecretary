import os
import tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from langchain_core.messages import AIMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.models import Base, Reminder
from app.db.repositories import JobRepository, ReminderRepository
from app.graphs.donna_agent import create_donna_agent_harness
from app.workers.reminder_delivery import ReminderDeliveryWorker


class Config:
    donna_max_agent_iterations = 4
    auto_reminder_suggestions_enabled = True
    embedding_model = "gemini-embedding-2-preview"
    gemini_api_keys = []
    reminder_worker_interval_seconds = 60
    reminder_worker_batch_size = 20
    app_timezone = "Europe/London"
    allowed_telegram_user_ids = "999"


class DisabledConfig(Config):
    auto_reminder_suggestions_enabled = False


class ScriptedLLM:
    def __init__(self, responses):
        self.responses = list(responses)

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        response = self.responses.pop(0) if self.responses else "Done."
        if isinstance(response, AIMessage):
            return response
        return AIMessage(content=str(response))


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append({"chat_id": chat_id, "text": text, "kwargs": kwargs})
        return SimpleNamespace(message_id=len(self.sent))


def tool_message(name, args, call_id="call-1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


@pytest_asyncio.fixture
async def db_factory():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp.name}", echo=False)
    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield factory
    finally:
        await engine.dispose()
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


async def _approve(harness, pending, message_id, chat_id="c1"):
    return await harness.handle_callback(
        user_id="u1",
        chat_id=chat_id,
        message_id=message_id,
        callback_action="confirm",
        callback_payload={"workflow_id": pending["workflow_id"]},
    )


@pytest.mark.asyncio
async def test_implied_follow_up_proposes_and_creates_linked_reminder_then_worker_delivers(db_factory):
    due_time = (datetime.now(timezone.utc) - timedelta(minutes=5)).replace(microsecond=0)
    harness = create_donna_agent_harness(
        session_factory=db_factory,
        persistent_state=True,
        config=Config(),
        llm=ScriptedLLM([
            tool_message(
                "save_application",
                {
                    "raw_text": "Saved Steel Door. Follow up next week.",
                    "company_name": "Steel Door",
                    "role_title": "Analyst",
                    "next_action": "Follow up with Steel Door",
                    "next_action_at_local": due_time.isoformat(),
                },
                "save-1",
            ),
        ]),
    )

    save_proposal = await harness.handle_message(
        user_id="u1",
        chat_id="12345",
        message_id="m1",
        text="Saved Steel Door. Follow up next week.",
    )
    assert save_proposal.pending_workflow["tool_name"] == "save_application"

    reminder_proposal = await _approve(harness, save_proposal.pending_workflow, "confirm-save", chat_id="12345")
    assert reminder_proposal.pending_workflow["tool_name"] == "create_reminder"
    assert "Follow up with Steel Door" in reminder_proposal.final_response

    async with db_factory() as session:
        reminders_before = (await session.execute(select(Reminder))).scalars().all()
    assert reminders_before == []

    created = await _approve(harness, reminder_proposal.pending_workflow, "confirm-reminder", chat_id="12345")
    # The reply wording comes from the LLM; the real contract is that the reminder workflow
    # completed and the row exists (asserted below) — not exact phrasing.
    assert created.pending_workflow["status"] == "completed"

    async with db_factory() as session:
        reminders = (await session.execute(select(Reminder))).scalars().all()
        assert len(reminders) == 1
        reminder = reminders[0]
        assert reminder.job_id is not None
        assert reminder.metadata_json["user_id"] == "u1"
        assert reminder.metadata_json["chat_id"] == "12345"

    bot = FakeBot()
    worker = ReminderDeliveryWorker(db_factory, bot, Config())
    delivered = await worker.tick()

    assert delivered == 1
    assert len(bot.sent) == 1
    assert "Steel Door" in bot.sent[0]["text"]
    assert "Analyst" in bot.sent[0]["text"]


@pytest.mark.asyncio
async def test_no_future_action_and_disabled_flag_do_not_propose_reminder(db_factory):
    no_future = create_donna_agent_harness(
        session_factory=db_factory,
        persistent_state=True,
        config=Config(),
        llm=ScriptedLLM([
            tool_message(
                "save_application",
                {"raw_text": "Saved Steel Door.", "company_name": "Steel Door"},
                "save-no-future",
            )
        ]),
    )
    save_proposal = await no_future.handle_message(
        user_id="u1", chat_id="c1", message_id="m2", text="Saved Steel Door."
    )
    after_save = await _approve(no_future, save_proposal.pending_workflow, "confirm-no-future")
    assert after_save.pending_workflow["tool_name"] == "save_application"
    assert after_save.pending_workflow["status"] == "completed"
    assert "reminder" not in after_save.final_response.lower()

    future_time = (datetime.now(timezone.utc) + timedelta(days=7)).replace(microsecond=0)
    disabled = create_donna_agent_harness(
        session_factory=db_factory,
        persistent_state=True,
        config=DisabledConfig(),
        llm=ScriptedLLM([
            tool_message(
                "save_application",
                {
                    "raw_text": "Saved Quiet Co. Follow up next week.",
                    "company_name": "Quiet Co",
                    "next_action": "Follow up with Quiet Co",
                    "next_action_at_local": future_time.isoformat(),
                },
                "save-disabled",
            )
        ]),
    )
    disabled_proposal = await disabled.handle_message(
        user_id="u1", chat_id="c2", message_id="m3", text="Saved Quiet Co."
    )
    after_disabled_save = await disabled.handle_callback(
        user_id="u1",
        chat_id="c2",
        message_id="confirm-disabled",
        callback_action="confirm",
        callback_payload={"workflow_id": disabled_proposal.pending_workflow["workflow_id"]},
    )
    assert after_disabled_save.pending_workflow["tool_name"] == "save_application"
    assert after_disabled_save.pending_workflow["status"] == "completed"


@pytest.mark.asyncio
async def test_duplicate_open_reminder_suppresses_auto_proposal(db_factory):
    future_time = (datetime.now(timezone.utc) + timedelta(days=7)).replace(microsecond=0)
    async with db_factory() as session:
        async with session.begin():
            job = await JobRepository(session).create_job("Steel Door", "Analyst", status="applied")
            await ReminderRepository(session).create_reminder(
                task="Follow up with Steel Door",
                reminder_at=future_time,
                job_id=job.id,
                metadata_json={"user_id": "u1", "chat_id": "c1"},
            )

    harness = create_donna_agent_harness(
        session_factory=db_factory,
        persistent_state=True,
        config=Config(),
        llm=ScriptedLLM([
            tool_message(
                "update_case",
                {
                    "job_id": str(job.id),
                    "event_type": "follow_up_email",
                    "summary": "Follow-up sent.",
                    "job_field_updates": {
                        "next_action": "Follow up with Steel Door",
                        "next_action_at": future_time.isoformat(),
                    },
                },
                "update-dup",
            )
        ]),
    )
    update_proposal = await harness.handle_message(
        user_id="u1", chat_id="c1", message_id="m4", text="I followed up with Steel Door"
    )
    after_update = await _approve(harness, update_proposal.pending_workflow, "confirm-update")

    assert after_update.pending_workflow["tool_name"] == "update_case"
    assert after_update.pending_workflow["status"] == "completed"
    async with db_factory() as session:
        reminders = (await session.execute(select(Reminder))).scalars().all()
    assert len(reminders) == 1
