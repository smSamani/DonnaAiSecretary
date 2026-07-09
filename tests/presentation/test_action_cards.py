import unittest
from app.presentation.action_cards import (
    build_reminder_completed_card,
    build_reminder_cancelled_card,
    build_reminder_updated_card
)

class TestActionCards(unittest.TestCase):
    def test_build_reminder_completed_card(self):
        card = build_reminder_completed_card("Call Steel Door")
        self.assertEqual(card.title, "✅ Reminder completed")
        self.assertEqual(card.sections[0].title, "Task")
        self.assertEqual(card.sections[0].content, "Call Steel Door")
        self.assertEqual(card.sections[1].title, "Status")
        self.assertEqual(card.sections[1].content, "Pending → Done")

    def test_build_reminder_cancelled_card(self):
        card = build_reminder_cancelled_card("Call Steel Door")
        self.assertEqual(card.title, "🚫 Reminder cancelled")
        self.assertEqual(card.sections[0].title, "Task")
        self.assertEqual(card.sections[0].content, "Call Steel Door")
        self.assertEqual(card.sections[1].title, "Status")
        self.assertEqual(card.sections[1].content, "Pending → Cancelled")

    def test_build_reminder_updated_card(self):
        card = build_reminder_updated_card("Call Steel Door", "Old time", "New time")
        self.assertEqual(card.title, "✏️ Reminder updated")
        self.assertEqual(card.sections[0].title, "Task")
        self.assertEqual(card.sections[0].content, "Call Steel Door")
        self.assertEqual(card.sections[1].title, "Time")
        self.assertEqual(card.sections[1].content, "Old time → New time")

if __name__ == '__main__':
    unittest.main()
