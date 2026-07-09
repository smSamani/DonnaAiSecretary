import unittest
import asyncio

try:
    import aiosqlite
    import sqlalchemy
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.tools.save_application_note import SaveApplicationNoteTool, SaveApplicationNoteInput
    from app.ai.extraction import ApplicationExtraction
    from app.memory.context_resolver import ContextResolution
    from app.db.repositories import JobRepository
    DB_TESTING_AVAILABLE = True
except ImportError:
    DB_TESTING_AVAILABLE = False

@unittest.skipUnless(DB_TESTING_AVAILABLE, "SQLAlchemy missing")
class TestSaveApplicationNote(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = get_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.factory = get_session_factory("sqlite+aiosqlite:///:memory:")
        self.session = self.factory()

    async def asyncTearDown(self):
        await self.session.close()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

    async def test_save_ambiguous(self):
        tool = SaveApplicationNoteTool(self.factory)
        extraction = ApplicationExtraction(company_name="", confidence=1.0)
        res = ContextResolution(company=None, source="test", needs_clarification=True)
        inp = SaveApplicationNoteInput(
            user_id="u", chat_id="c", message_id="m1", raw_text="test",
            extraction=extraction, resolved_context=res
        )
        out = await tool.execute(inp)
        self.assertFalse(out.success)
        self.assertTrue(out.needs_user_input)

    async def test_save_new_job_idempotent(self):
        tool = SaveApplicationNoteTool(self.factory)
        extraction = ApplicationExtraction(company_name="Google", role_title="Dev", confidence=1.0)
        res = ContextResolution(company=None, source="test")
        inp = SaveApplicationNoteInput(
            user_id="u", chat_id="c", message_id="m2", raw_text="Applied to google",
            extraction=extraction, resolved_context=res
        )
        
        # First save
        out1 = await tool.execute(inp)
        self.assertTrue(out1.success)
        self.assertIsNotNone(out1.job_id)
        
        # Second save (idempotency check)
        out2 = await tool.execute(inp)
        self.assertTrue(out2.success)
        self.assertIn("Skipped duplicate save.", out2.warnings)
        
        # Ensure only 1 job
        self.session.expire_all()
        repo = JobRepository(self.session)
        jobs = await repo.find_by_company_name("Google")
        self.assertEqual(len(jobs), 1)

if __name__ == '__main__':
    unittest.main()
