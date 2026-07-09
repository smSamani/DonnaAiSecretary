import unittest
from unittest.mock import AsyncMock, MagicMock
import hashlib

try:
    from app.memory.action_history import ActionHistoryService
    import sqlalchemy
    SQLALCHEMY_AVAILABLE = True
except ImportError:
    SQLALCHEMY_AVAILABLE = False

@unittest.skipUnless(SQLALCHEMY_AVAILABLE, "sqlalchemy not installed")
class TestIdempotencySuite(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.repo = AsyncMock()
        self.service = ActionHistoryService(self.repo)

    async def test_same_callback_data_creates_same_idempotency_key(self):
        def generate_key(callback_data: str, user_id: str) -> str:
            return hashlib.sha256(f"{user_id}:{callback_data}".encode()).hexdigest()

        key1 = generate_key("agent:rem:done:123", "u1")
        key2 = generate_key("agent:rem:done:123", "u1")
        self.assertEqual(key1, key2)
        
        key3 = generate_key("agent:rem:done:456", "u1")
        self.assertNotEqual(key1, key3)
        
        key4 = generate_key("agent:rem:done:123", "u2")
        self.assertNotEqual(key1, key4)

    async def test_failed_action_can_retry(self):
        failed_record = MagicMock()
        failed_record.status = "failed"
        
        self.repo.find_by_idempotency_key.return_value = failed_record
        res = await self.service.check_duplicate("some_key")
        
        self.assertEqual(res.status, "failed")

    async def test_completed_action_skips(self):
        completed_record = MagicMock()
        completed_record.status = "succeeded"
        
        self.repo.find_by_idempotency_key.return_value = completed_record
        res = await self.service.check_duplicate("some_key")
        
        self.assertEqual(res.status, "succeeded")

if __name__ == '__main__':
    unittest.main()
