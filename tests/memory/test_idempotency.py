import unittest
from app.memory.idempotency import build_idempotency_key

class TestIdempotency(unittest.TestCase):
    def test_build_idempotency_key_deterministic(self):
        key1 = build_idempotency_key(
            action_type="mark_done",
            user_id="u1",
            chat_id="c1",
            message_id="m1",
            target_id="r1"
        )
        key2 = build_idempotency_key(
            action_type="mark_done",
            user_id="u1",
            chat_id="c1",
            message_id="m1",
            target_id="r1"
        )
        self.assertEqual(key1, key2)

    def test_build_idempotency_key_different(self):
        key1 = build_idempotency_key(action_type="a1", user_id="u1", chat_id="c1")
        key2 = build_idempotency_key(action_type="a2", user_id="u1", chat_id="c1")
        self.assertNotEqual(key1, key2)

if __name__ == '__main__':
    unittest.main()
