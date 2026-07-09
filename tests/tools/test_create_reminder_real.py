import unittest
import asyncio
from datetime import datetime, timezone

try:
    import aiosqlite
    import sqlalchemy
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.tools.create_reminder import CreateReminderTool, CreateReminderInput
    from app.db.repositories import JobRepository, ReminderRepository
    DB_TESTING_AVAILABLE = True
except ImportError:
    DB_TESTING_AVAILABLE = False

@unittest.skipUnless(DB_TESTING_AVAILABLE, "SQLAlchemy missing")
class TestCreateReminderReal(unittest.IsolatedAsyncioTestCase):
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

    async def test_create_reminder_missing_time(self):
        tool = CreateReminderTool(self.factory)
        inp = CreateReminderInput(user_id="u", chat_id="c", message_id="m", task="Interview")
        out = await tool.execute(inp)
        self.assertFalse(out.success)
        self.assertTrue(out.needs_user_input)
        self.assertEqual(out.interrupt_type, "missing_reminder_time")

    async def test_create_reminder_success(self):
        job_repo = JobRepository(self.session)
        await job_repo.create_job("Stripe", "Dev")
        await self.session.commit()
        
        tool = CreateReminderTool(self.factory)
        inp = CreateReminderInput(
            user_id="u", chat_id="c", message_id="m1", task="Follow up",
            time_text="2026-08-01T10:00:00+00:00", target_company_hint="Stripe"
        )
        out = await tool.execute(inp)
        self.assertTrue(out.success)
        self.assertIsNotNone(out.reminder_id)
        self.assertIsNotNone(out.job_id)
        
        # Check idempotency
        out2 = await tool.execute(inp)
        self.assertTrue(out2.success)
        self.assertIn("Skipped duplicate", out2.warnings[0])
        
        # Verify db
        self.session.expire_all()
        repo = ReminderRepository(self.session)
        import uuid
        rems = await repo.list_for_job(uuid.UUID(out.job_id))
        self.assertEqual(len(rems), 1)

if __name__ == '__main__':
    unittest.main()
