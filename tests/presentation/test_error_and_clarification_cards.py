import unittest
from app.presentation.clarification_cards import (
    build_missing_reminder_time_card,
    build_ambiguous_company_card,
    build_company_context_mismatch_card,
    build_destructive_action_confirmation_card,
    build_ambiguous_reminder_target_card
)
from app.presentation.error_cards import (
    build_unsupported_action_card,
    build_safe_failure_card
)

class TestErrorAndClarificationCards(unittest.TestCase):
    def test_missing_reminder_time_card(self):
        card = build_missing_reminder_time_card("Call them")
        self.assertEqual(card.title, "❓ Missing time")
        self.assertIn("Call them", card.sections[0].content)

    def test_ambiguous_company_card(self):
        card = build_ambiguous_company_card("Did you mean A or B?")
        self.assertEqual(card.title, "❓ Which company?")
        self.assertEqual(card.sections[0].content, "Did you mean A or B?")

    def test_company_context_mismatch_card(self):
        card = build_company_context_mismatch_card(
            "Driving Test Success Limited", "j1", "Steel Door", "j2"
        )
        self.assertEqual(card.title, "❓ Company mismatch")
        self.assertEqual(card.sections[0].content, "I found a different company in your note.")
        self.assertEqual(len(card.buttons), 3)
        self.assertEqual(card.buttons[0][0].text, "Driving Test Success Limited")
        self.assertEqual(card.buttons[1][0].text, "Attach to Steel Door")

    def test_destructive_action_confirmation_card(self):
        card = build_destructive_action_confirmation_card("delete reminder", "t1")
        self.assertEqual(card.title, "⚠️ Confirmation Required")
        self.assertIn("delete reminder", card.sections[0].content)
        self.assertEqual(len(card.buttons), 1)
        self.assertEqual(card.buttons[0][0].text, "Confirm")

    def test_ambiguous_reminder_target_card(self):
        card = build_ambiguous_reminder_target_card("Which one?")
        self.assertEqual(card.title, "❓ Which reminder?")
        self.assertEqual(card.sections[0].content, "Which one?")

    def test_unsupported_action_card(self):
        card = build_unsupported_action_card()
        self.assertEqual(card.title, "❌ Unsupported Action")
        self.assertIn("I cannot do that action yet", card.sections[0].content)

    def test_safe_failure_card(self):
        card = build_safe_failure_card()
        self.assertEqual(card.title, "⚠️ Action Failed")
        self.assertIn("could not complete that safely", card.sections[0].content)

if __name__ == '__main__':
    unittest.main()
