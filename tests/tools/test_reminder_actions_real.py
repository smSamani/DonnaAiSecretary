import unittest
import asyncio
from datetime import datetime, timezone

try:
    import aiosqlite
    import sqlalchemy
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.tools.reminder_actions import ReminderActionTool, ReminderActionInput
    from app.db.repositories import ReminderRepository
    DB_TESTING_AVAILABLE = True
except ImportError:
    DB_TESTING_AVAILABLE = False

@unittest.skipUnless(DB_TESTING_AVAILABLE, "SQLAlchemy missing")
class TestReminderActionsReal(unittest.IsolatedAsyncioTestCase):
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

    async def test_reminder_action_mark_done(self):
        repo = ReminderRepository(self.session)
        rem = await repo.create_reminder("Test", datetime.now(timezone.utc))
        await self.session.commit()
        
        tool = ReminderActionTool(self.factory)
        inp = ReminderActionInput(
            user_id="u", chat_id="c", message_id="m",
            action_type="mark_done", callback_reminder_id=str(rem.id)
        )
        
        out = await tool.execute(inp)
        self.assertTrue(out.success)
        self.assertEqual(out.action_performed, "mark_done")
        
        # Expire session so it fetches the latest from DB
        rem_id = rem.id
        self.session.expire_all()
        updated = await repo.get_reminder(rem_id)
        self.assertEqual(updated.status, "done")
        self.assertIsNotNone(updated.completed_at)

        # Idempotent re-run
        out2 = await tool.execute(inp)
        self.assertTrue(out2.success)
        self.assertIn("Skipped duplicate", out2.warnings[0])

if __name__ == '__main__':
    unittest.main()
