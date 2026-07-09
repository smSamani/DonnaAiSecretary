import unittest
from app.memory.working_memory import WorkingMemory
from app.memory.context_resolver import ContextResolver

class TestContextResolver(unittest.TestCase):
    def setUp(self):
        self.resolver = ContextResolver()

    def test_explicit_company_beats_active_context(self):
        wm = WorkingMemory(active_company="Steel Door")
        result = self.resolver.resolve(explicit_company="Driving Test Success Limited", working_memory=wm)
        
        self.assertEqual(result.company, "Driving Test Success Limited")
        self.assertEqual(result.source, "explicit_message")
        self.assertFalse(result.needs_clarification)

    def test_fallback_to_working_memory(self):
        wm = WorkingMemory(active_company="Steel Door")
        result = self.resolver.resolve(explicit_company=None, working_memory=wm)
        
        self.assertEqual(result.company, "Steel Door")
        self.assertEqual(result.source, "working_memory")
        self.assertFalse(result.needs_clarification)

    def test_fallback_to_reply_context_over_working_memory(self):
        wm = WorkingMemory(active_company="Steel Door")
        result = self.resolver.resolve(reply_company="Previous Company", working_memory=wm)
        
        self.assertEqual(result.company, "Previous Company")
        self.assertEqual(result.source, "reply_context")
        self.assertFalse(result.needs_clarification)

    def test_no_context_needs_clarification(self):
        result = self.resolver.resolve()
        self.assertIsNone(result.company)
        self.assertEqual(result.source, "none")
        self.assertTrue(result.needs_clarification)

if __name__ == '__main__':
    unittest.main()
