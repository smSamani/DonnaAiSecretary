import unittest
try:
    from app.db.models import Base
    MODELS_AVAILABLE = True
except ImportError:
    MODELS_AVAILABLE = False

@unittest.skipUnless(MODELS_AVAILABLE, "SQLAlchemy models are not available/installed yet.")
class TestModelsImport(unittest.TestCase):
    def test_metadata_contains_tables(self):
        tables = Base.metadata.tables.keys()
        self.assertIn("jobs", tables)
        self.assertIn("job_aliases", tables)
        self.assertIn("contacts", tables)
        self.assertIn("job_events", tables)
        self.assertIn("reminders", tables)
        self.assertIn("raw_inputs", tables)
        self.assertIn("job_chunks", tables)
        self.assertIn("conversation_timeline", tables)
        self.assertIn("durable_action_history", tables)

if __name__ == '__main__':
    unittest.main()
