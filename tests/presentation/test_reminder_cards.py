import unittest
from datetime import datetime, timezone
from app.presentation.reminder_cards import build_reminder_set_card, build_missing_time_card

class TestReminderCards(unittest.TestCase):
    def test_build_reminder_set_card(self):
        dt = datetime(2026, 7, 7, 10, 0, tzinfo=timezone.utc)
        card = build_reminder_set_card(
            task="Call Steel Door",
            reminder_at=dt,
            company="Steel Door Company Limited",
            contact_name="Jordan",
            contact_phone="01785 526016",
            reminder_id="r1",
            job_id="j1"
        )
        self.assertEqual(card.title, "⏰ Reminder set")
        self.assertEqual(len(card.sections), 4)
        self.assertEqual(card.sections[0].title, "Company")
        self.assertEqual(card.sections[0].content, "Steel Door Company Limited")
        self.assertEqual(card.sections[1].title, "Task")
        self.assertEqual(card.sections[1].content, "Call Steel Door")
        self.assertEqual(card.sections[2].title, "Time")
        self.assertEqual(card.sections[2].content, "Tue, 7 Jul at 10:00 UTC")
        self.assertEqual(card.sections[3].title, "Contact")
        self.assertEqual(card.sections[3].content, "Jordan\n01785 526016")
        
        self.assertEqual(len(card.buttons), 3) # reminder has 2 rows, job context has 1
        
    def test_build_missing_time_card(self):
        card = build_missing_time_card("Interview")
        self.assertEqual(card.title, "⏰ Missing Time")
        self.assertIn("Interview", card.sections[0].content)

if __name__ == '__main__':
    unittest.main()
