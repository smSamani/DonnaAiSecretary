import unittest
import asyncio
import uuid
try:
    import sqlalchemy
    import aiosqlite
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base, ConversationTimeline
    from app.db.repositories import TimelineRepository
    from app.memory.conversation_timeline import ConversationTimelineService
    DB_TESTING_AVAILABLE = True
except ImportError:
    DB_TESTING_AVAILABLE = False

@unittest.skipUnless(DB_TESTING_AVAILABLE, "SQLAlchemy missing")

class TestConversationTimeline(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = get_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.factory = get_session_factory("sqlite+aiosqlite:///:memory:")
        self.session = self.factory()
        self.repo = TimelineRepository(self.session)
        self.service = ConversationTimelineService(self.repo)

    async def asyncTearDown(self):
        await self.session.close()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

    async def test_record_user_message(self):
        t = await self.service.record_user_message("u1", "c1", "m1")
        self.assertEqual(t.turn_type, "user_message")
        
        found = await self.service.get_turn("m1")
        self.assertIsNotNone(found)
        self.assertEqual(found.user_id, "u1")
        
    async def test_record_bot_response(self):
        job_id = uuid.uuid4()
        t = await self.service.record_bot_response("u1", "c1", "m2", card_type="job_card", related_job_id=job_id)
        self.assertEqual(t.turn_type, "bot_response")
        self.assertEqual(t.related_job_id, job_id)
        self.assertEqual(t.metadata_json["card_type"], "job_card")
        
        found = await self.service.get_turn("m2")
        self.assertIsNotNone(found)
        self.assertEqual(found.related_job_id, job_id)

if __name__ == '__main__':
    unittest.main()
