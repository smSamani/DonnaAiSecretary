import unittest
from app.memory.context_resolver import ContextResolver

class TestContextSwitchFlows(unittest.TestCase):
    def test_active_context_overridden_by_explicit(self):
        resolver = ContextResolver()
        class WM:
            active_company = "Steel Door"
        res = resolver.resolve(explicit_company="Driving Test", working_memory=WM())
        self.assertEqual(res.company, "Driving Test")
        
    def test_reply_context_overrides_all(self):
        resolver = ContextResolver()
        class WM:
            active_company = "Steel Door"
        res = resolver.resolve(explicit_company="Google", reply_company="Driving Test", working_memory=WM())
        self.assertEqual(res.company, "Driving Test")

    def test_ambiguous_blocks_unsafe_write(self):
        resolver = ContextResolver()
        class WM:
            active_company = None
        res = resolver.resolve(explicit_company=None, working_memory=WM(), message_text="new app")
        self.assertTrue(res.needs_clarification)

if __name__ == '__main__':
    unittest.main()
