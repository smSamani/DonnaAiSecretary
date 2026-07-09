import unittest
from datetime import datetime, timezone
try:
    import sqlalchemy
    from app.tools.create_reminder import ReminderExtraction
    DB_TESTING_AVAILABLE = True
except ImportError:
    DB_TESTING_AVAILABLE = False

@unittest.skipUnless(DB_TESTING_AVAILABLE, "SQLAlchemy missing")
class TestCreateReminder(unittest.TestCase):
    def test_explicit_time_parsed(self):
        ext = ReminderExtraction(task="Call", reminder_time_str="2026-07-07T10:00:00+00:00")
        dt = ext.reminder_time
        self.assertIsNotNone(dt)
        self.assertEqual(dt.tzinfo, timezone.utc)

    def test_missing_time_is_none(self):
        ext = ReminderExtraction(task="Call")
        self.assertIsNone(ext.reminder_time)

if __name__ == "__main__":
    unittest.main()
