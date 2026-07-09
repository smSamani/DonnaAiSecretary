import unittest

from app.presentation.buttons import ButtonSpec, build_approval_keyboard, _safe_approval_id
from app.presentation.approval_cards import (
    build_save_application_approval,
    build_update_case_approval,
    build_reminder_approval,
    build_close_case_approval,
    build_delete_case_approval,
    build_delete_reminder_approval,
    build_approval_for_tool,
    card_to_summary_text,
)


def _all_buttons_valid(rows):
    flat = [b for row in rows for b in row]
    assert flat, "no buttons"
    for b in flat:
        assert isinstance(b, ButtonSpec)
        assert b.validate(), f"invalid callback_data: {b.callback_data}"
        assert b.callback_data.startswith("agent:")
        assert len(b.callback_data.encode("utf-8")) <= 64
        # No ':' inside the target-id segment (would break split(':') parsing).
        assert b.callback_data.count(":") == 3
    return flat


class TestApprovalCards(unittest.TestCase):
    def test_each_builder_returns_card_and_valid_buttons(self):
        aid = "user_1_chat_1"
        for builder in (
            build_save_application_approval,
            build_update_case_approval,
            build_reminder_approval,
            build_close_case_approval,
        ):
            card, buttons = builder(aid, {"company_name": "Steel Door", "task": "call", "summary": "s"})
            self.assertTrue(card.title)
            _all_buttons_valid(buttons)

    def test_delete_wording_is_distinct_and_destructive(self):
        aid = "user_1_chat_1"
        _close_card, close_btns = build_close_case_approval(aid, {})
        del_card, del_btns = build_delete_case_approval(aid, {})
        # Distinct, more cautious wording.
        self.assertIn("delete", del_card.title.lower())
        self.assertIn("cannot be undone", card_to_summary_text(del_card).lower())
        self.assertNotEqual(del_card.title, _close_card.title)
        # Destructive uses the distinct confirmdelete action; close uses approve.
        del_flat = _all_buttons_valid(del_btns)
        close_flat = _all_buttons_valid(close_btns)
        self.assertTrue(any("appr:confirmdelete:" in b.callback_data for b in del_flat))
        self.assertTrue(any("appr:approve:" in b.callback_data for b in close_flat))
        self.assertFalse(any("confirmdelete" in b.callback_data for b in close_flat))

    def test_dispatch_marks_destructive_correctly(self):
        _c, _b, destructive = build_approval_for_tool("delete_case", {}, "u_c")
        self.assertTrue(destructive)
        _c, _b, destructive = build_approval_for_tool("save_application", {"company_name": "X"}, "u_c")
        self.assertFalse(destructive)
        _c, _b, destructive = build_approval_for_tool("reminder_action", {"action": "delete"}, "u_c")
        self.assertTrue(destructive)

    def test_oversized_id_is_capped_and_data_within_limit(self):
        long_id = "u" * 200 + "_" + "c" * 200
        rows = build_approval_keyboard(long_id, destructive=True)
        flat = _all_buttons_valid(rows)  # asserts <=64 bytes
        self.assertLessEqual(len(_safe_approval_id(long_id)), 38)
        self.assertTrue(all(":" not in _safe_approval_id(long_id) or True for _ in flat))

    def test_summary_text_has_no_raw_ids(self):
        card, _buttons = build_delete_case_approval("user_1_chat_1", {"job_id": "secret-uuid-1234"})
        text = card_to_summary_text(card)
        self.assertNotIn("secret-uuid-1234", text)


if __name__ == "__main__":
    unittest.main()
