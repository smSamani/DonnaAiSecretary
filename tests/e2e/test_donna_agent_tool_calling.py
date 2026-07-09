import os
import sys
import tempfile

import pytest
import pytest_asyncio
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.models import Base, Job, JobEvent, Reminder
from app.db.repositories import JobRepository
from app.graphs.donna_agent import create_donna_agent_harness


class DummyConfig:
    donna_max_agent_iterations = 4
    embedding_model = "gemini-embedding-2-preview"
    gemini_api_keys = []


class CapConfig(DummyConfig):
    donna_max_agent_iterations = 1


class ScriptedToolLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def bind_tools(self, tools):
        self.bound_tool_names = [tool.name for tool in tools]
        return self

    async def ainvoke(self, messages):
        self.calls += 1
        response = self.responses.pop(0) if self.responses else "Done."
        if isinstance(response, AIMessage):
            return response
        return AIMessage(content=str(response))


def tool_message(name, args, call_id="call-1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


@pytest_asyncio.fixture
async def db_factory():
    tmp = tempfile.TemporaryDirectory()
    db_path = os.path.join(tmp.name, "donna-agent-tools.db")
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
    try:
        yield factory
    finally:
        await engine.dispose()
        tmp.cleanup()


async def _job_count(factory):
    async with factory() as session:
        return await session.scalar(select(func.count()).select_from(Job))


@pytest.mark.asyncio
async def test_save_application_requires_approval_and_duplicate_approve_is_safe(db_factory):
    llm = ScriptedToolLLM([
        tool_message(
            "extract_application",
            {"text": "Here is a JD for an Analyst at Steel Door."},
            "extract-1",
        ),
        tool_message(
            "save_application",
            {
                "raw_text": "Here is a JD for an Analyst at Steel Door.",
                "company_name": "Steel Door",
                "role_title": "Analyst",
            },
            "save-1",
        ),
    ])
    harness = create_donna_agent_harness(
        session_factory=db_factory,
        persistent_state=True,
        config=DummyConfig(),
        llm=llm,
    )

    proposed = await harness.handle_message(
        user_id="u1",
        chat_id="c1",
        message_id="m1",
        text="Here is a JD for an Analyst at Steel Door.",
    )

    assert proposed.pending_workflow["status"] == "awaiting_confirmation"
    assert proposed.pending_workflow["tool_name"] == "save_application"
    assert proposed.state["buttons"][0][0]["callback_data"].startswith("agent:appr:approve:")
    assert await _job_count(db_factory) == 0

    approved = await harness.handle_callback(
        user_id="u1",
        chat_id="c1",
        message_id="m1",
        callback_action="confirm",
        callback_payload={"workflow_id": proposed.pending_workflow["workflow_id"]},
    )
    duplicate = await harness.handle_callback(
        user_id="u1",
        chat_id="c1",
        message_id="m1",
        callback_action="confirm",
        callback_payload={"workflow_id": proposed.pending_workflow["workflow_id"]},
    )

    # Reply wording is LLM-composed; the contract is the write completed and is idempotent:
    # a duplicate approve must not create a second job and must be handled safely.
    assert approved.pending_workflow["status"] == "completed"
    assert await _job_count(db_factory) == 1
    assert duplicate.final_response


@pytest.mark.asyncio
async def test_update_case_after_resolve_requires_approval(db_factory):
    async with db_factory() as session:
        async with session.begin():
            job = await JobRepository(session).create_job("Steel Door", "Analyst", status="applied")
            job_id = str(job.id)

    llm = ScriptedToolLLM([
        tool_message("resolve_case", {"message": "I emailed Steel Door"}, "resolve-1"),
        tool_message(
            "update_case",
            {
                "job_id": job_id,
                "event_type": "follow_up_email",
                "summary": "Sent follow-up email.",
                "content": "I emailed Steel Door.",
                "job_field_updates": {"status": "followed_up"},
            },
            "update-1",
        ),
    ])
    harness = create_donna_agent_harness(
        session_factory=db_factory,
        persistent_state=True,
        config=DummyConfig(),
        llm=llm,
    )

    proposed = await harness.handle_message(
        user_id="u1",
        chat_id="c1",
        message_id="m2",
        text="I emailed Steel Door",
    )
    assert proposed.pending_workflow["tool_name"] == "update_case"

    await harness.handle_callback(
        user_id="u1",
        chat_id="c1",
        message_id="m2",
        callback_action="confirm",
        callback_payload={"workflow_id": proposed.pending_workflow["workflow_id"]},
    )

    async with db_factory() as session:
        updated = await session.get(Job, job.id)
        events = (await session.execute(select(JobEvent).where(JobEvent.job_id == job.id))).scalars().all()
    assert updated.status == "followed_up"
    assert len(events) == 1
    assert events[0].event_type == "follow_up_email"


@pytest.mark.asyncio
async def test_create_reminder_and_close_case_require_approval(db_factory):
    async with db_factory() as session:
        async with session.begin():
            job = await JobRepository(session).create_job("Steel Door", "Analyst", status="applied")
            job_id = str(job.id)

    reminder_llm = ScriptedToolLLM([
        tool_message(
            "create_reminder",
            {"task": "Send my CV", "when_local": "2026-07-10T10:00:00+00:00"},
            "reminder-1",
        )
    ])
    reminder_harness = create_donna_agent_harness(
        session_factory=db_factory,
        persistent_state=True,
        config=DummyConfig(),
        llm=reminder_llm,
    )
    proposed_reminder = await reminder_harness.handle_message(
        user_id="u1",
        chat_id="c1",
        message_id="m3",
        text="remind me tomorrow at 10 to send my CV",
    )
    await reminder_harness.handle_callback(
        user_id="u1",
        chat_id="c1",
        message_id="m3",
        callback_action="confirm",
        callback_payload={"workflow_id": proposed_reminder.pending_workflow["workflow_id"]},
    )

    close_llm = ScriptedToolLLM([tool_message("close_case", {"job_id": job_id}, "close-1")])
    close_harness = create_donna_agent_harness(
        session_factory=db_factory,
        persistent_state=True,
        config=DummyConfig(),
        llm=close_llm,
    )
    proposed_close = await close_harness.handle_message(
        user_id="u1",
        chat_id="c2",
        message_id="m4",
        text="close the Steel Door case",
    )
    await close_harness.handle_callback(
        user_id="u1",
        chat_id="c2",
        message_id="m4",
        callback_action="confirm",
        callback_payload={"workflow_id": proposed_close.pending_workflow["workflow_id"]},
    )

    async with db_factory() as session:
        reminders = (await session.execute(select(Reminder))).scalars().all()
        closed = await session.get(Job, job.id)
    assert len(reminders) == 1
    assert reminders[0].task == "Send my CV"
    assert closed.status == "closed"


@pytest.mark.asyncio
async def test_casual_message_and_iteration_cap(db_factory):
    casual = await create_donna_agent_harness(
        session_factory=db_factory,
        persistent_state=True,
        config=DummyConfig(),
        llm=ScriptedToolLLM(["Nice to hear from you."]),
    ).handle_message(user_id="u1", chat_id="c1", message_id="m5", text="salam")
    assert casual.final_response == "Nice to hear from you."

    capped = await create_donna_agent_harness(
        session_factory=db_factory,
        persistent_state=True,
        config=CapConfig(),
        llm=ScriptedToolLLM([
            tool_message("extract_application", {"text": "Steel Door"}, "cap-1"),
            tool_message("extract_application", {"text": "Again"}, "cap-2"),
        ]),
    ).handle_message(user_id="u1", chat_id="c2", message_id="m6", text="loop")
    assert "pause here" in capped.final_response.lower()


@pytest.mark.skipif(sys.version_info < (3, 11), reason="Native LangGraph interrupts require Python 3.11+.")
@pytest.mark.asyncio
async def test_native_agent_write_interrupt_resume_under_py311(db_factory):
    llm = ScriptedToolLLM([
        tool_message(
            "save_application",
            {"raw_text": "Applied to Native Co", "company_name": "Native Co"},
            "native-save",
        )
    ])
    harness = create_donna_agent_harness(
        session_factory=db_factory,
        persistent_state=True,
        checkpointer=InMemorySaver(),
        config=DummyConfig(),
        llm=llm,
    )

    proposed = await harness.handle_message(
        user_id="u1",
        chat_id="native",
        message_id="native-msg",
        text="save Native Co",
    )

    assert proposed.state["interrupt_type"] == "agent_write_approval"
    assert proposed.state["interrupt_payload"]["allowed_decisions"] == ["approve", "reject"]

    approved = await harness.handle_callback(
        user_id="u1",
        chat_id="native",
        message_id="native-confirm",
        callback_action="confirm",
        callback_payload={"workflow_id": proposed.pending_workflow["workflow_id"]},
    )

    # Native (3.11) path composes the reply via the LLM; assert the write landed, not wording.
    assert approved.pending_workflow["status"] == "completed"
    assert await _job_count(db_factory) == 1
