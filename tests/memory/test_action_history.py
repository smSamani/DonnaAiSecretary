import unittest
import asyncio

try:
    import aiosqlite
    import sqlalchemy
    from app.db.session import get_engine, get_session_factory
    from app.db.models import Base
    from app.db.repositories import ActionHistoryRepository
    from app.memory.action_history import ActionHistoryService
    DB_TESTING_AVAILABLE = True
except ImportError:
    DB_TESTING_AVAILABLE = False

@unittest.skipUnless(DB_TESTING_AVAILABLE, "SQLAlchemy/aiosqlite missing")
class TestActionHistory(unittest.IsolatedAsyncioTestCase):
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

    async def test_action_history_lifecycle(self):
        repo = ActionHistoryRepository(self.session)
        service = ActionHistoryService(repo)
        
        # Start
        action = await service.start_action(
            user_id="u1", chat_id="c1", action_type="save", idempotency_key="key1"
        )
        self.assertEqual(action.status, "pending")
        
        # Check Duplicate
        dup = await service.check_duplicate("key1")
        self.assertIsNotNone(dup)
        self.assertEqual(dup.id, action.id)
        
        # Mark Success
        updated = await service.mark_success(action.id)
        self.assertEqual(updated.status, "succeeded")
        
    async def test_action_history_skipped(self):
        repo = ActionHistoryRepository(self.session)
        service = ActionHistoryService(repo)
        
        action = await service.start_action(
            user_id="u1", chat_id="c1", action_type="save", idempotency_key="key2"
        )
        updated = await service.mark_skipped(action.id, "duplicate")
        self.assertEqual(updated.status, "skipped_duplicate")

if __name__ == '__main__':
    unittest.main()
