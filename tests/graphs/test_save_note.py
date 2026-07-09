import unittest
from app.memory.working_memory import WorkingMemory
from app.memory.context_resolver import ContextResolver

class TestSaveNoteCritical(unittest.TestCase):
    def setUp(self):
        self.resolver = ContextResolver()

    def test_explicit_beats_active(self):
        wm = WorkingMemory(active_company="Steel Door")
        res = self.resolver.resolve(explicit_company="Driving Test Success Limited", working_memory=wm)
        self.assertEqual(res.company, "Driving Test Success Limited")
        self.assertEqual(res.source, "explicit_message")

    def test_no_explicit_uses_active(self):
        wm = WorkingMemory(active_company="Steel Door")
        res = self.resolver.resolve(explicit_company=None, working_memory=wm)
        self.assertEqual(res.company, "Steel Door")
        self.assertEqual(res.source, "working_memory")
        self.assertFalse(res.needs_clarification)

    def test_new_jadid_forces_new_application(self):
        wm = WorkingMemory(active_company="Steel Door")
        res = self.resolver.resolve(explicit_company=None, working_memory=wm, message_text="This is for a jadid application")
        self.assertTrue(res.is_new_application)
        self.assertTrue(res.needs_clarification)

    def test_correction_flow(self):
        res = self.resolver.resolve(message_text="This is a correction, wrong company")
        self.assertTrue(res.is_correction)
        self.assertTrue(res.needs_clarification)

if __name__ == "__main__":
    unittest.main()
