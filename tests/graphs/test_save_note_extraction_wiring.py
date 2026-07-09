"""Proves TASK 002 wiring: _execute_save_note runs the structured extractor and
persists real Job fields (role_title, work_mode) instead of the old hardcoded role."""
import os
import uuid
import tempfile
import unittest

try:
    import aiosqlite  # noqa: F401
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from app.db.models import Base
    from app.db.repositories import JobRepository
    from app.ai.extraction import ApplicationExtractor
    from app.graphs.donna_graph import DonnaGraphTestHarness
    WIRING_TESTING_AVAILABLE = True
except ImportError:
    WIRING_TESTING_AVAILABLE = False


@unittest.skipUnless(WIRING_TESTING_AVAILABLE, "SQLAlchemy/aiosqlite missing")
class TestSaveNoteExtractionWiring(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.url = f"sqlite+aiosqlite:///{self._tmp.name}"
        self.engine = create_async_engine(self.url)
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.factory = async_sessionmaker(
            bind=self.engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
        )

    async def asyncTearDown(self):
        await self.engine.dispose()
        try:
            os.unlink(self._tmp.name)
        except OSError:
            pass

    async def test_execute_save_note_persists_structured_fields(self):
        harness = DonnaGraphTestHarness(
            now_local="2026-07-09T10:00:00",
            session_factory=self.factory,
            use_real_tools=True,
            extractor=ApplicationExtractor(),  # deterministic, no network
        )
        state = {
            "user_id": "u1",
            "chat_id": "c1",
            "message_id": "m1",
            "user_text": "Software Engineer position at Google. Remote role. Requirements: Python.",
        }
        result = await harness._execute_save_note(state, {"company": "Google", "note": "applied"})
        self.assertTrue(result["success"])

        async with self.factory() as session:
            jobs = await JobRepository(session).find_by_company_name("Google")
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.role_title, "Software Engineer")  # not the old hardcoded "Analyst"
        self.assertEqual(job.work_mode, "remote")


if __name__ == "__main__":
    unittest.main()
