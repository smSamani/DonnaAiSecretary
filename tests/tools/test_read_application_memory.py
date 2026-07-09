import unittest
import asyncio

try:
    import aiosqlite
    import sqlalchemy
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.tools.read_application_memory import ReadApplicationMemoryTool, ReadApplicationMemoryInput
    from app.memory.context_resolver import ResolutionResult
    DB_TESTING_AVAILABLE = True
except ImportError:
    DB_TESTING_AVAILABLE = False

@unittest.skipUnless(DB_TESTING_AVAILABLE, "SQLAlchemy missing")
class TestReadApplicationMemory(unittest.IsolatedAsyncioTestCase):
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

    async def test_read_memory_no_company(self):
        tool = ReadApplicationMemoryTool(self.factory)
        inp = ReadApplicationMemoryInput(user_id="u", chat_id="c", question="What's next?")
        out = await tool.execute(inp)
        self.assertFalse(out.success)
        self.assertIn("Needs clarification", out.warnings[0])

    async def test_read_memory_with_company(self):
        from app.db.repositories import JobRepository
        job_repo = JobRepository(self.session)
        await job_repo.create_job("Google", "Engineer")
        
        tool = ReadApplicationMemoryTool(self.factory)
        res = ResolutionResult(company="Google", source="test")
        inp = ReadApplicationMemoryInput(user_id="u", chat_id="c", question="Status?", resolved_context=res)
        out = await tool.execute(inp)
        
        self.assertTrue(out.success)
        self.assertEqual(out.company_name, "Google")
        self.assertEqual(out.role_title, "Engineer")

if __name__ == '__main__':
    unittest.main()
