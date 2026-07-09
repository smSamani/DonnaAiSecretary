import sys
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.ai.extraction import ApplicationExtraction
from app.ai.llm_factory import get_gemini_llm_with_rotation
from app.db.models import Base, DurableActionHistory, Job, RawInput
from app.db.repositories import JobEventRepository
from app.memory.context_resolver import ContextResolution
from app.tools.save_application_note import SaveApplicationNoteInput, SaveApplicationNoteTool
from app.utils.sanitization import sanitize_string


def save_input(message_id="m1", company="Rollback Corp"):
    return SaveApplicationNoteInput(
        user_id="u1",
        chat_id="c1",
        message_id=message_id,
        raw_text=f"{company} backend note",
        extraction=ApplicationExtraction(
            company_name=company,
            confidence=1.0,
            role_title="Engineer",
        ),
        resolved_context=ContextResolution(company=company, source="explicit"),
    )


@pytest.fixture
def secretish_error():
    # Fake key split across literals so no contiguous AIza-key appears in source (secret scanners);
    # the runtime value still exercises the AIza redaction pattern.
    return (
        "Traceback (most recent call last): TELEGRAM_BOT_TOKEN=raw-token "
        + "GEMINI_API_KEY_1=" + "AIza" + "abcdefghijklmnopqrstuvwxyz123456 "
        + "postgresql://admin-user:password-value@example.invalid/db"
    )


def test_sanitize_string_removes_runtime_secret_shapes(secretish_error):
    sanitized = sanitize_string(secretish_error)

    assert "raw-token" not in sanitized
    assert "AIza" not in sanitized
    assert "admin:password" not in sanitized
    assert "Traceback (most recent call last)" not in sanitized
    assert "[REDACTED]" in sanitized


def test_gemini_llm_rotation_builds_primary_with_fallbacks(monkeypatch):
    class FakeGemini:
        instances = []

        def __init__(self, model, google_api_key, temperature):
            self.model = model
            self.google_api_key = google_api_key
            self.temperature = temperature
            self.fallbacks = []
            FakeGemini.instances.append(self)

        def with_fallbacks(self, fallbacks):
            self.fallbacks = fallbacks
            return self

    monkeypatch.setitem(
        sys.modules,
        "langchain_google_genai",
        SimpleNamespace(ChatGoogleGenerativeAI=FakeGemini),
    )
    config = SimpleNamespace(gemini_api_keys=["key-primary", "key-fallback"])

    llm = get_gemini_llm_with_rotation("routing-model", config, temperature=0.2)

    assert llm.google_api_key == "key-primary"
    assert [fallback.google_api_key for fallback in llm.fallbacks] == ["key-fallback"]
    assert [instance.model for instance in FakeGemini.instances] == ["routing-model", "routing-model"]


@pytest.mark.asyncio
async def test_db_failure_rolls_back_partial_write_and_next_session_works(tmp_path, monkeypatch, secretish_error):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'failure_recovery.db'}", echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    try:
        tool = SaveApplicationNoteTool(session_factory)
        original_create_event = JobEventRepository.create_event

        async def fail_create_event(self, *args, **kwargs):
            raise RuntimeError(secretish_error)

        with monkeypatch.context() as patch:
            patch.setattr(JobEventRepository, "create_event", fail_create_event)
            failed = await tool.execute(save_input(message_id="bad", company="Rollback Corp"))

        assert not failed.success
        assert failed.warnings == ["I could not complete that safely. Please try again or rephrase the request."]
        assert "raw-token" not in " ".join(failed.warnings)

        async with session_factory() as session:
            jobs = (await session.execute(select(Job))).scalars().all()
            raw_inputs = (await session.execute(select(RawInput))).scalars().all()
            actions = (await session.execute(select(DurableActionHistory))).scalars().all()
            assert jobs == []
            assert raw_inputs == []
            assert len(actions) == 1
            assert actions[0].status == "failed"
            assert "raw-token" not in actions[0].error_summary
            assert "admin-user:password-value" not in actions[0].error_summary
            assert "Traceback" not in actions[0].error_summary

        monkeypatch.setattr(JobEventRepository, "create_event", original_create_event)
        recovered = await tool.execute(save_input(message_id="good", company="Recovered Corp"))

        assert recovered.success
        async with session_factory() as session:
            names = (await session.execute(select(Job.company_name))).scalars().all()
            assert names == ["Recovered Corp"]
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()
