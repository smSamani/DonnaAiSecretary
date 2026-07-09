from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.ai.case_resolver as case_resolver_module
from app.ai.case_resolver import CaseResolver
from app.db.models import Base
from app.db.repositories import JobAliasRepository, JobRepository


class DummyConfig:
    embedding_model = "gemini-embedding-2-preview"
    gemini_api_keys = []


@pytest_asyncio.fixture
async def session_factory(tmp_path):
    db_path = tmp_path / "case_resolver.db"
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


async def _create_job(session_factory, company, role="Engineer"):
    async with session_factory() as session:
        async with session.begin():
            job = await JobRepository(session).create_job(company, role, status="applied")
            return job.id


@pytest.mark.asyncio
async def test_explicit_company_beats_active_job(session_factory):
    steel_id = await _create_job(session_factory, "Steel Door")
    other_id = await _create_job(session_factory, "Other Co")
    resolver = CaseResolver(session_factory, DummyConfig())

    result = await resolver.resolve(
        message_text="I emailed Steel Door",
        explicit_company="Steel Door",
        active_job_id=str(other_id),
    )

    assert result.job_id == str(steel_id)
    assert result.company_name == "Steel Door"
    assert result.source == "explicit"
    assert result.confidence == 1.0


@pytest.mark.asyncio
async def test_reply_company_resolves(session_factory):
    job_id = await _create_job(session_factory, "Reply Co")
    resolver = CaseResolver(session_factory, DummyConfig())

    result = await resolver.resolve(message_text="I followed up", reply_company="Reply Co")

    assert result.job_id == str(job_id)
    assert result.source == "reply"


@pytest.mark.asyncio
async def test_alias_resolves(session_factory):
    job_id = await _create_job(session_factory, "Steel Door", role="Analyst")
    async with session_factory() as session:
        async with session.begin():
            await JobAliasRepository(session).create_alias(job_id, "analyst role")

    resolver = CaseResolver(session_factory, DummyConfig())
    result = await resolver.resolve(message_text="I heard back about the analyst role")

    assert result.job_id == str(job_id)
    assert result.source == "alias"


@pytest.mark.asyncio
async def test_semantic_single_match_resolves(session_factory, monkeypatch):
    job_id = await _create_job(session_factory, "Semantic Co")

    async def fake_embed_text(text, config):
        return [0.1] * 768

    async def fake_search(self, embedding, limit=5):
        return [SimpleNamespace(job_id=job_id, score=0.91)]

    monkeypatch.setattr(case_resolver_module.embeddings_module, "embed_text", fake_embed_text)
    monkeypatch.setattr(case_resolver_module.SemanticChunkRepository, "search", fake_search)

    resolver = CaseResolver(session_factory, DummyConfig())
    result = await resolver.resolve(message_text="The backend Python position replied")

    assert result.job_id == str(job_id)
    assert result.company_name == "Semantic Co"
    assert result.source == "semantic"


@pytest.mark.asyncio
async def test_ambiguous_aliases_need_clarification(session_factory):
    first_id = await _create_job(session_factory, "First Co", role="Analyst")
    second_id = await _create_job(session_factory, "Second Co", role="Analyst")
    async with session_factory() as session:
        async with session.begin():
            alias_repo = JobAliasRepository(session)
            await alias_repo.create_alias(first_id, "analyst role")
            await alias_repo.create_alias(second_id, "analyst role")

    resolver = CaseResolver(session_factory, DummyConfig())
    result = await resolver.resolve(message_text="Any update on the analyst role?")

    assert result.needs_clarification
    assert result.source == "ambiguous"
    assert {candidate["company_name"] for candidate in result.candidates} == {
        "First Co",
        "Second Co",
    }


@pytest.mark.asyncio
async def test_no_embeddings_path_does_not_throw(session_factory, monkeypatch):
    await _create_job(session_factory, "Quiet Co")

    async def fake_embed_text(text, config):
        return None

    monkeypatch.setattr(case_resolver_module.embeddings_module, "embed_text", fake_embed_text)
    resolver = CaseResolver(session_factory, DummyConfig())

    result = await resolver.resolve(message_text="Something vague about a follow-up")

    assert result.needs_clarification
    assert result.source == "none"
