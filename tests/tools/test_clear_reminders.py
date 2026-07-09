import os
import tempfile
import unittest
from datetime import datetime, timezone, timedelta

try:
    import aiosqlite  # noqa: F401
    from sqlalchemy import select, func
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from app.db.models import Base, Reminder
    from app.db.repositories import ReminderRepository
    from app.tools.clear_reminders import ClearRemindersTool, ClearRemindersInput
    AVAILABLE = True
except ImportError:
    AVAILABLE = False


@unittest.skipUnless(AVAILABLE, "SQLAlchemy/aiosqlite missing")
class TestClearReminders(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.engine = create_async_engine(f"sqlite+aiosqlite:///{self._tmp.name}")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.factory = async_sessionmaker(bind=self.engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)

    async def asyncTearDown(self):
        await self.engine.dispose()
        try:
            os.unlink(self._tmp.name)
        except OSError:
            pass

    async def _seed(self, chat_id, n):
        async with self.factory() as s:
            async with s.begin():
                for i in range(n):
                    await ReminderRepository(s).create_reminder(
                        task=f"t{i}", reminder_at=datetime.now(timezone.utc) + timedelta(days=i + 1),
                        metadata_json={"user_id": "u", "chat_id": chat_id},
                    )

    async def _count(self):
        async with self.factory() as s:
            return await s.scalar(select(func.count()).select_from(Reminder))

    async def test_clears_only_the_chats_reminders_and_is_idempotent(self):
        await self._seed("C1", 3)
        await self._seed("OTHER", 2)

        out = await ClearRemindersTool(self.factory).execute(
            ClearRemindersInput(user_id="u", chat_id="C1", message_id="m1")
        )
        self.assertTrue(out.success)
        self.assertEqual(out.deleted_count, 3)
        self.assertEqual(await self._count(), 2)  # OTHER chat's reminders untouched

        # Duplicate call (same message id) is a safe no-op reporting the prior result.
        dup = await ClearRemindersTool(self.factory).execute(
            ClearRemindersInput(user_id="u", chat_id="C1", message_id="m1")
        )
        self.assertTrue(dup.success)
        self.assertEqual(await self._count(), 2)

    async def test_clear_with_no_reminders_is_safe(self):
        out = await ClearRemindersTool(self.factory).execute(
            ClearRemindersInput(user_id="u", chat_id="EMPTY", message_id="m1")
        )
        self.assertTrue(out.success)
        self.assertEqual(out.deleted_count, 0)


if __name__ == "__main__":
    unittest.main()
