import unittest

from app.presentation.buttons import build_approval_keyboard, _safe_approval_id


def _parse(callback_data):
    """Mirror telegram_callbacks.handle_agent_callback parsing (data.split(':'))."""
    parts = callback_data.split(":")
    assert len(parts) >= 4, f"unparseable: {callback_data}"
    return {"domain": parts[1], "action": parts[2], "target_id": parts[3]}


def _resume_decision(action):
    """Mirror the telegram_callbacks appr mapping -> agent handle_callback decision."""
    pending = "confirm" if action in {"approve", "confirmdelete"} else "cancel"
    # agent.handle_callback: decision = "approve" if action == "confirm" else "reject"
    return "approve" if pending == "confirm" else "reject"


class TestApprovalCallbacks(unittest.TestCase):
    def test_approve_and_reject_round_trip(self):
        rows = build_approval_keyboard("user_1_chat_1")
        flat = [b for row in rows for b in row]
        by_action = {_parse(b.callback_data)["action"]: b for b in flat}
        self.assertIn("approve", by_action)
        self.assertIn("reject", by_action)
        self.assertEqual(_resume_decision("approve"), "approve")
        self.assertEqual(_resume_decision("reject"), "reject")
        # target_id (approval_id) round-trips exactly.
        self.assertEqual(_parse(by_action["approve"].callback_data)["target_id"], "user_1_chat_1")

    def test_confirmdelete_maps_to_approve(self):
        rows = build_approval_keyboard("user_1_chat_1", destructive=True)
        flat = [b for row in rows for b in row]
        actions = {_parse(b.callback_data)["action"] for b in flat}
        self.assertEqual(actions, {"confirmdelete", "reject"})
        self.assertEqual(_resume_decision("confirmdelete"), "approve")
        self.assertEqual(_resume_decision("reject"), "reject")

    def test_domain_is_appr(self):
        rows = build_approval_keyboard("abc")
        for row in rows:
            for b in row:
                self.assertEqual(_parse(b.callback_data)["domain"], "appr")

    def test_oversized_id_capped_and_parses(self):
        long_id = "x" * 300
        rows = build_approval_keyboard(long_id, destructive=True)
        for row in rows:
            for b in row:
                self.assertLessEqual(len(b.callback_data.encode("utf-8")), 64)
                parsed = _parse(b.callback_data)
                # capped id round-trips to exactly what the button carries
                self.assertEqual(parsed["target_id"], _safe_approval_id(long_id))


if __name__ == "__main__":
    unittest.main()
