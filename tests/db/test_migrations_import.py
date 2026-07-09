import unittest
import importlib

try:
    import alembic
    ALEMBIC_AVAILABLE = True
except ImportError:
    ALEMBIC_AVAILABLE = False

@unittest.skipUnless(ALEMBIC_AVAILABLE, "Alembic not installed yet.")
class TestMigrationsImport(unittest.TestCase):
    def test_migration_exists(self):
        try:
            m = importlib.import_module("app.db.migrations.versions.001_initial_schema")
            self.assertEqual(m.revision, '001')
        except ImportError:
            self.fail("Migration script could not be imported")

if __name__ == '__main__':
    unittest.main()
