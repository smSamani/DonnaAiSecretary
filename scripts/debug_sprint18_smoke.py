#!/usr/bin/env python3
"""Sprint 18 smoke check: exercises the new components without network or real Telegram.

Covers: deterministic extractor, case resolver no-network path, proactive worker tick against
a temp DB, generalized approval card (destructive), and agent harness construction. Exits 0 on
success, non-zero (with a sanitized message) on any failure. Wired into run_all_debug_checks.py.
"""
import asyncio
import os
import sys
import tempfile
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace

# Ensure repo root on path when run directly.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class _FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append((chat_id, text))
        return SimpleNamespace(message_id=len(self.sent))


async def _run():
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from app.db.models import Base
    from app.db.repositories import ReminderRepository
    from app.ai.extraction import ApplicationExtractor
    from app.ai.case_resolver import CaseResolver
    from app.workers.reminder_delivery import ReminderDeliveryWorker
    from app.presentation.approval_cards import build_approval_for_tool
    from app.graphs.donna_agent import create_donna_agent_harness

    # 1. Deterministic extractor
    ex = await ApplicationExtractor().extract("Software Engineer position at Google. Remote.")
    assert ex.is_job_application and ex.company_name == "Google", "extractor smoke failed"

    # 2. Generalized approval card (destructive)
    _card, _btns, destructive = build_approval_for_tool("delete_case", {}, "u_c")
    assert destructive, "delete_case must be destructive"

    cfg = SimpleNamespace(
        reminder_worker_interval_seconds=60,
        reminder_worker_batch_size=20,
        app_timezone="Europe/London",
        allowed_telegram_user_ids="999",
        donna_max_agent_iterations=4,
        embedding_model="gemini-embedding-2-preview",
        gemini_api_keys=[],
    )

    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp.name}")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)

        # 3. Case resolver no-network path (no embeddings/LLM) does not throw.
        res = await CaseResolver(factory, cfg, llm=None).resolve(message_text="anything")
        assert res is not None, "resolver smoke failed"

        # 4. Worker tick delivers a due reminder exactly once.
        async with factory() as session:
            async with session.begin():
                await ReminderRepository(session).create_reminder(
                    task="smoke reminder",
                    reminder_at=datetime.now(timezone.utc) - timedelta(hours=1),
                    status="pending",
                    metadata_json={"chat_id": "12345"},
                )
        bot = _FakeBot()
        delivered = await ReminderDeliveryWorker(factory, bot, cfg).tick()
        assert delivered == 1 and len(bot.sent) == 1, "worker tick smoke failed"

        # 5. Agent harness builds.
        harness = create_donna_agent_harness(session_factory=factory, config=cfg, llm=None)
        assert harness is not None, "agent harness smoke failed"
    finally:
        await engine.dispose()
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


def main():
    try:
        asyncio.run(_run())
    except Exception as exc:
        # Sanitized: only the assertion label, never data.
        print(f"Sprint 18 smoke FAILED: {type(exc).__name__}: {exc}")
        sys.exit(1)
    print("Sprint 18 smoke OK: extractor, resolver, worker tick, approval card, agent harness.")


if __name__ == "__main__":
    main()
