"""Sprint 18 integrated end-to-end (TASK 009, local half).

Drives the bounded agent (TASK 005) with a scripted LLM through the generalized approval
path (TASK 008) against a real (SQLite) DB and the frozen write tools (003), proving the
pieces work together: approve → write persists; destructive delete uses the cautious
confirm and removes data; casual chat makes no writes. Per-flow behavior is covered in the
individual task tests; this proves the integration.
"""
import os
import tempfile

import pytest
import pytest_asyncio
from langchain_core.messages import AIMessage
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.models import Base, Job
from app.db.repositories import JobRepository
from app.graphs.donna_agent import create_donna_agent_harness


class DummyConfig:
    donna_max_agent_iterations = 4
    embedding_model = "gemini-embedding-2-preview"
    gemini_api_keys = []
    auto_reminder_suggestions_enabled = False  # keep this test's flows explicit


class ScriptedToolLLM:
    def __init__(self, responses):
        self.responses = list(responses)

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        response = self.responses.pop(0) if self.responses else "Done."
        return response if isinstance(response, AIMessage) else AIMessage(content=str(response))


def tool_call(name, args, call_id="c1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


@pytest_asyncio.fixture
async def db_factory():
    tmp = tempfile.TemporaryDirectory()
    engine = create_async_engine(f"sqlite+aiosqlite:///{os.path.join(tmp.name, 's18.db')}", echo=False)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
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


async def _first_job_id(factory):
    async with factory() as session:
        row = (await session.execute(select(Job))).scalars().first()
        return str(row.id) if row else None


def _make_harness(factory, llm):
    return create_donna_agent_harness(
        session_factory=factory, persistent_state=True, config=DummyConfig(), llm=llm
    )


@pytest.mark.asyncio
async def test_case_lifecycle_save_close_delete_via_approval(db_factory):
    # 1. SAVE — proposed, gated, then approved -> Job persisted.
    save_llm = ScriptedToolLLM([
        tool_call("save_application",
                  {"raw_text": "JD: Analyst at Steel Door", "company_name": "Steel Door", "role_title": "Analyst"},
                  "save-1"),
        "Saved.",
    ])
    h = _make_harness(db_factory, save_llm)
    proposed = await h.handle_message(user_id="u1", chat_id="c1", message_id="m1", text="save this JD")
    assert proposed.pending_workflow["status"] == "awaiting_confirmation"
    assert proposed.state["buttons"][0][0]["callback_data"].startswith("agent:appr:approve:")
    assert await _job_count(db_factory) == 0  # nothing written before approval
    await h.handle_callback(user_id="u1", chat_id="c1", message_id="m1",
                            callback_action="confirm", callback_payload={"workflow_id": "u1_c1"})
    assert await _job_count(db_factory) == 1

    job_id = await _first_job_id(db_factory)

    # 2. CLOSE — approved -> status closed (non-destructive approve button).
    close_llm = ScriptedToolLLM([tool_call("close_case", {"job_id": job_id}, "close-1"), "Closed."])
    h2 = _make_harness(db_factory, close_llm)
    close_proposed = await h2.handle_message(user_id="u1", chat_id="c1", message_id="m2", text="close it")
    assert close_proposed.state["buttons"][0][0]["callback_data"].startswith("agent:appr:approve:")
    await h2.handle_callback(user_id="u1", chat_id="c1", message_id="m2",
                             callback_action="confirm", callback_payload={"workflow_id": "u1_c1"})
    async with db_factory() as session:
        job = await JobRepository(session).get_job(__import__("uuid").UUID(job_id))
    assert job.status == "closed"

    # 3. DELETE — destructive: cautious confirmdelete button; approve -> removed.
    del_llm = ScriptedToolLLM([tool_call("delete_case", {"job_id": job_id}, "del-1"), "Deleted."])
    h3 = _make_harness(db_factory, del_llm)
    del_proposed = await h3.handle_message(user_id="u1", chat_id="c1", message_id="m3", text="delete it")
    flat = [b for row in del_proposed.state["buttons"] for b in row]
    assert any("appr:confirmdelete:" in b["callback_data"] for b in flat), "delete must use cautious confirm"
    assert await _job_count(db_factory) == 1  # still there before approval
    await h3.handle_callback(user_id="u1", chat_id="c1", message_id="m3",
                             callback_action="confirm", callback_payload={"workflow_id": "u1_c1"})
    assert await _job_count(db_factory) == 0


@pytest.mark.asyncio
async def test_reject_writes_nothing(db_factory):
    llm = ScriptedToolLLM([
        tool_call("save_application", {"raw_text": "JD", "company_name": "Acme"}, "s1"),
        "Okay, I won't.",
    ])
    h = _make_harness(db_factory, llm)
    await h.handle_message(user_id="u1", chat_id="c1", message_id="m1", text="save")
    await h.handle_callback(user_id="u1", chat_id="c1", message_id="m1",
                            callback_action="cancel", callback_payload={"workflow_id": "u1_c1"})
    assert await _job_count(db_factory) == 0


@pytest.mark.asyncio
async def test_casual_conversation_makes_no_writes(db_factory):
    llm = ScriptedToolLLM(["Salam! How can I help with your job hunt today?"])
    h = _make_harness(db_factory, llm)
    result = await h.handle_message(user_id="u1", chat_id="c1", message_id="m1", text="salam khoobi?")
    assert result.pending_workflow is None
    assert await _job_count(db_factory) == 0
    assert result.final_response


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-q"]))
