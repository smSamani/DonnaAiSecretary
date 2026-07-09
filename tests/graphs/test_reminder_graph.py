import unittest
try:
    import sqlalchemy
    from app.graphs.reminder_graph import ReminderState, ReminderNodes
    from app.tools.create_reminder import ReminderExtraction
    DB_TESTING_AVAILABLE = True
except ImportError:
    DB_TESTING_AVAILABLE = False

class DummyRepo:
    def __init__(self):
        self.saved_count = 0
    def save(self, data):
        self.saved_count += 1

@unittest.skipUnless(DB_TESTING_AVAILABLE, "SQLAlchemy missing")
class TestReminderGraph(unittest.TestCase):
    def setUp(self):
        self.repo = DummyRepo()
        self.nodes = ReminderNodes(repository=self.repo)

    def test_missing_time_triggers_interrupt(self):
        state = ReminderState(extraction=ReminderExtraction(task="Call"))
        state = self.nodes.check_time(state)
        self.assertTrue(state.get("missing_reminder_time"))

    def test_resume_validates_value(self):
        state = ReminderState(
            extraction=ReminderExtraction(task="Call"),
            missing_reminder_time=True
        )
        state = self.nodes.handle_resume(state, "2026-07-07T10:00:00+00:00")
        self.assertFalse(state.get("missing_reminder_time"))
        self.assertEqual(state["extraction"].reminder_time_str, "2026-07-07T10:00:00+00:00")

    def test_final_write_is_idempotent(self):
        state = ReminderState(
            extraction=ReminderExtraction(task="Call", reminder_time_str="2026-07-07T10:00:00+00:00"),
            confirmed=True
        )
        state = self.nodes.save_reminder(state)
        self.assertTrue(state.get("save_success"))
        self.assertEqual(self.repo.saved_count, 1)

        state = self.nodes.save_reminder(state)
        self.assertEqual(self.repo.saved_count, 1)

if __name__ == "__main__":
    unittest.main()
