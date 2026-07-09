import unittest
import json
from app.graphs.base import BaseGraphState

class TestBaseGraphState(unittest.TestCase):
    def test_serialization(self):
        state: BaseGraphState = {
            "request_id": "req_1",
            "user_id": "u_1",
            "chat_id": "c_1",
            "message_id": "m_1",
            "text": "hello",
            "input_type": "text",
            "timezone": "UTC",
            "reply_to_message_id": None,
            "reply_summary": None,
            "intent": "greeting",
            "memory_snapshot": {"key": "val"},
            "resolved_context": {"job_id": "123"},
            "tool_input": {"arg": "1"},
            "tool_result": {"status": "ok"},
            "card_payload": {"title": "Hello"},
            "buttons": [{"text": "OK", "callback_data": "ok"}],
            "needs_user_input": False,
            "interrupt_type": None,
            "interrupt_payload": None,
            "resume_value": None,
            "idempotency_key": "idem_1",
            "action_history_id": "act_1",
            "timeline_ids": ["t_1", "t_2"],
            "errors": [],
            "warnings": ["warn_1"]
        }
        
        # Test if it can be JSON serialized
        try:
            serialized = json.dumps(state)
            deserialized = json.loads(serialized)
            self.assertEqual(deserialized["request_id"], "req_1")
            self.assertEqual(deserialized["memory_snapshot"]["key"], "val")
            self.assertEqual(deserialized["needs_user_input"], False)
        except TypeError as e:
            self.fail(f"State is not serializable: {e}")

if __name__ == "__main__":
    unittest.main()
