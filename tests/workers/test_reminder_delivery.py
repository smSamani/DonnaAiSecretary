import os
import uuid
import tempfile
import unittest
from types import SimpleNamespace
from datetime import datetime, timezone, timedelta

try:
    import aiosqlite  # noqa: F401
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from app.db.models import Base, Reminder, Job
    from app.db.repositories import ReminderRepository, JobRepository
    from app.workers.reminder_delivery import ReminderDeliveryWorker
    WORKER_TESTING_AVAILABLE = True
except ImportError:
    WORKER_TESTING_AVAILABLE = False


class FakeBot:
    """Records send_message calls. Optionally raises when `fail_marker` appears in text."""

    def __init__(self, fail_marker=None, fail_always=False):
        self.sent = []
        self.fail_marker = fail_marker
        self.fail_always = fail_always

    async def send_message(self, chat_id, text, **kwargs):
        if self.fail_always or (self.fail_marker and self.fail_marker in text):
            raise RuntimeError("simulated telegram send failure")
        self.sent.append({"chat_id": chat_id, "text": text, "kwargs": kwargs})
        return SimpleNamespace(message_id=len(self.sent))


def _config():
    return SimpleNamespace(
        reminder_worker_interval_seconds=60,
        reminder_worker_batch_size=20,
        app_timezone="Europe/London",
        allowed_telegram_user_ids="999",
    )


@unittest.skipUnless(WORKER_TESTING_AVAILABLE, "SQLAlchemy/aiosqlite missing")
class TestReminderDeliveryWorker(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # File-backed SQLite so writes commit and are visible across separate sessions.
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

    async def _add_reminder(self, *, task, when, chat_id="12345", job_id=None, status="pending"):
        async with self.factory() as session:
            async with session.begin():
                rem = await ReminderRepository(session).create_reminder(
                    task=task,
                    reminder_at=when,
                    status=status,
                    job_id=job_id,
                    metadata_json={"chat_id": chat_id} if chat_id else None,
                )
                return rem.id

    async def _add_job(self, **fields):
        async with self.factory() as session:
            async with session.begin():
                job = await JobRepository(session).create_job(**fields)
                return job.id

    async def _get_reminder(self, rid):
        async with self.factory() as session:
            return await ReminderRepository(session).get_reminder(rid)

    async def test_due_reminder_is_delivered_once_and_marked(self):
        past = datetime.now(timezone.utc) - timedelta(hours=1)
        rid = await self._add_reminder(task="Call recruiter", when=past)

        bot = FakeBot()
        worker = ReminderDeliveryWorker(self.factory, bot, _config())
        delivered = await worker.tick()

        self.assertEqual(delivered, 1)
        self.assertEqual(len(bot.sent), 1)
        self.assertEqual(bot.sent[0]["chat_id"], 12345)
        self.assertIn("Call recruiter", bot.sent[0]["text"])
        rem = await self._get_reminder(rid)
        self.assertIsNotNone(rem.delivered_at)
        self.assertEqual(rem.status, "pending")  # stays actionable

    async def test_future_reminder_not_delivered(self):
        future = datetime.now(timezone.utc) + timedelta(days=1)
        await self._add_reminder(task="Later", when=future)

        bot = FakeBot()
        worker = ReminderDeliveryWorker(self.factory, bot, _config())
        delivered = await worker.tick()

        self.assertEqual(delivered, 0)
        self.assertEqual(len(bot.sent), 0)

    async def test_delivery_is_idempotent_across_ticks(self):
        past = datetime.now(timezone.utc) - timedelta(hours=2)
        await self._add_reminder(task="Once only", when=past)

        bot = FakeBot()
        worker = ReminderDeliveryWorker(self.factory, bot, _config())
        first = await worker.tick()
        second = await worker.tick()

        self.assertEqual(first, 1)
        self.assertEqual(second, 0)
        self.assertEqual(len(bot.sent), 1)

    async def test_reminder_with_job_includes_summary(self):
        job_id = await self._add_job(
            company_name="Steel Door", role_title="Analyst", status="interviewing",
            next_action="Send thank-you email",
        )
        past = datetime.now(timezone.utc) - timedelta(minutes=30)
        await self._add_reminder(task="Follow up", when=past, job_id=job_id)

        bot = FakeBot()
        worker = ReminderDeliveryWorker(self.factory, bot, _config())
        await worker.tick()

        text = bot.sent[0]["text"]
        self.assertIn("Steel Door", text)
        self.assertIn("Analyst", text)
        self.assertIn("interviewing", text)

    async def test_send_failure_leaves_undelivered_for_retry(self):
        past = datetime.now(timezone.utc) - timedelta(hours=1)
        rid = await self._add_reminder(task="Will fail", when=past)

        bot = FakeBot(fail_always=True)
        worker = ReminderDeliveryWorker(self.factory, bot, _config())
        delivered = await worker.tick()

        self.assertEqual(delivered, 0)
        rem = await self._get_reminder(rid)
        self.assertIsNone(rem.delivered_at)  # retried next tick

        # Next tick with a healthy bot delivers it.
        bot2 = FakeBot()
        worker2 = ReminderDeliveryWorker(self.factory, bot2, _config())
        delivered2 = await worker2.tick()
        self.assertEqual(delivered2, 1)
        rem2 = await self._get_reminder(rid)
        self.assertIsNotNone(rem2.delivered_at)

    async def test_one_failure_does_not_block_batch(self):
        past = datetime.now(timezone.utc) - timedelta(hours=1)
        good_id = await self._add_reminder(task="GOOD reminder", when=past)
        bad_id = await self._add_reminder(task="BADSEND reminder", when=past)

        bot = FakeBot(fail_marker="BADSEND")
        worker = ReminderDeliveryWorker(self.factory, bot, _config())
        delivered = await worker.tick()

        self.assertEqual(delivered, 1)
        good = await self._get_reminder(good_id)
        bad = await self._get_reminder(bad_id)
        self.assertIsNotNone(good.delivered_at)
        self.assertIsNone(bad.delivered_at)


if __name__ == "__main__":
    unittest.main()
