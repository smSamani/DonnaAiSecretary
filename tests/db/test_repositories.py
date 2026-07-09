import unittest
import asyncio

try:
    import aiosqlite
    import sqlalchemy
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.db.repositories import JobRepository, RawInputRepository
    DB_TESTING_AVAILABLE = True
except ImportError:
    DB_TESTING_AVAILABLE = False

@unittest.skipUnless(DB_TESTING_AVAILABLE, "SQLAlchemy/aiosqlite missing")
class TestRepositories(unittest.IsolatedAsyncioTestCase):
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

    async def test_job_repository_create_and_find(self):
        repo = JobRepository(self.session)
        job = await repo.create_job(company_name="Google", role_title="Software Engineer")
        self.assertIsNotNone(job.id)
        
        found = await repo.find_by_company_name("Google")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].id, job.id)
        self.assertEqual(found[0].role_title, "Software Engineer")

    async def test_raw_input_repository(self):
        repo = RawInputRepository(self.session)
        raw_input = await repo.create_raw_input(
            user_id="user1", chat_id="chat1", message_id="msg1",
            input_type="text", content="Hello"
        )
        self.assertIsNotNone(raw_input.id)
        
        found = await repo.get_raw_input(raw_input.id)
        self.assertIsNotNone(found)
        self.assertEqual(found.content, "Hello")

if __name__ == '__main__':
    unittest.main()
