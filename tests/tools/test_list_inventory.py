import unittest
import asyncio
from datetime import datetime, timezone, timedelta

try:
    import aiosqlite
    import sqlalchemy
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.tools.list_inventory import (
        ListOpenApplicationsTool, ListOpenApplicationsInput,
        ListRemindersTool, ListRemindersInput
    )
    from app.db.repositories import JobRepository, ReminderRepository
    DB_TESTING_AVAILABLE = True
except ImportError:
    DB_TESTING_AVAILABLE = False

@unittest.skipUnless(DB_TESTING_AVAILABLE, "SQLAlchemy missing")
class TestListInventory(unittest.IsolatedAsyncioTestCase):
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

    async def test_list_open_applications(self):
        repo = JobRepository(self.session)
        await repo.create_job("Google", "Dev", status="Applied")
        await repo.create_job("Meta", "Dev", status="Rejected")
        
        tool = ListOpenApplicationsTool(self.factory)
        inp = ListOpenApplicationsInput(user_id="u")
        out = await tool.execute(inp)
        
        self.assertTrue(out.success)
        # Should only list Google (since Meta is Rejected)
        self.assertEqual(len(out.jobs), 1)
        self.assertEqual(out.jobs[0]["company"], "Google")

    async def test_list_reminders(self):
        repo = ReminderRepository(self.session)
        await repo.create_reminder("Test", datetime.now(timezone.utc) + timedelta(days=1))
        
        tool = ListRemindersTool(self.factory)
        inp = ListRemindersInput(user_id="u")
        out = await tool.execute(inp)
        
        self.assertTrue(out.success)
        self.assertEqual(len(out.reminders), 1)

if __name__ == '__main__':
    unittest.main()
