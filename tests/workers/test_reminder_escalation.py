import os
import tempfile
import unittest
from types import SimpleNamespace
from datetime import datetime, timezone, timedelta

try:
    import aiosqlite  # noqa: F401
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from app.db.models import Base, Reminder
    from app.db.repositories import ReminderRepository
    from app.workers.reminder_delivery import ReminderDeliveryWorker
    AVAILABLE = True
except ImportError:
    AVAILABLE = False


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append({"chat_id": chat_id, "text": text})
        return SimpleNamespace(message_id=len(self.sent))


def _config():
    return SimpleNamespace(
        reminder_worker_interval_seconds=60, reminder_worker_batch_size=20,
        app_timezone="Europe/London", allowed_telegram_user_ids="999",
    )


@unittest.skipUnless(AVAILABLE, "SQLAlchemy/aiosqlite missing")
class TestReminderEscalation(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False); self._tmp.close()
        self.engine = create_async_engine(f"sqlite+aiosqlite:///{self._tmp.name}")
        async with self.engine.begin() as c:
            await c.run_sync(Base.metadata.create_all)
        self.factory = async_sessionmaker(bind=self.engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)

    async def asyncTearDown(self):
        await self.engine.dispose()
        try:
            os.unlink(self._tmp.name)
        except OSError:
            pass

    async def _add(self, task="call Melissa"):
        async with self.factory() as s:
            async with s.begin():
                r = await ReminderRepository(s).create_reminder(
                    task=task, reminder_at=datetime.now(timezone.utc) - timedelta(minutes=1),
                    metadata_json={"chat_id": "12345"},
                )
                return r.id

    async def _backdate(self, rid, *, stage, minutes_ago):
        async with self.factory() as s:
            async with s.begin():
                await ReminderRepository(s).set_escalation(
                    rid, stage=stage, last_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
                )

    async def _status(self, rid):
        async with self.factory() as s:
            return await ReminderRepository(s).get_reminder(rid)

    async def test_full_escalation_ladder(self):
        rid = await self._add()
        bot = FakeBot()
        worker = ReminderDeliveryWorker(self.factory, bot, _config())

        # 1) first delivery
        self.assertEqual(await worker.tick(), 1)
        self.assertEqual(len(bot.sent), 1)
        self.assertIn("call Melissa", bot.sent[0]["text"])
        self.assertNotIn("nudge", bot.sent[0]["text"].lower())

        # 2) nudge — 3 min after delivery (> 2 min)
        await self._backdate(rid, stage=0, minutes_ago=3)
        self.assertEqual(await worker.tick(), 1)
        self.assertIn("nudge", bot.sent[1]["text"].lower())

        # 3) final re-ask — 31 min after the nudge (> 30 min)
        await self._backdate(rid, stage=1, minutes_ago=31)
        self.assertEqual(await worker.tick(), 1)
        self.assertIn("last reminder", bot.sent[2]["text"].lower())

        # 4) done escalating — no more messages even long after
        await self._backdate(rid, stage=2, minutes_ago=999)
        self.assertEqual(await worker.tick(), 0)
        self.assertEqual(len(bot.sent), 3)

    async def test_mark_done_stops_escalation(self):
        rid = await self._add()
        bot = FakeBot()
        worker = ReminderDeliveryWorker(self.factory, bot, _config())
        self.assertEqual(await worker.tick(), 1)  # delivered

        # user marks it done
        async with self.factory() as s:
            async with s.begin():
                await ReminderRepository(s).mark_done(rid, datetime.now(timezone.utc))

        # even well past the nudge window, no further messages (it left the pending set)
        await self._backdate(rid, stage=0, minutes_ago=10)
        # note: mark_done set status=done; set_escalation only touches metadata, status stays done
        async with self.factory() as s:
            r = await ReminderRepository(s).get_reminder(rid)
        # re-assert status is done, then tick sends nothing
        self.assertEqual(r.status, "done")
        self.assertEqual(await worker.tick(), 0)
        self.assertEqual(len(bot.sent), 1)


if __name__ == "__main__":
    unittest.main()
