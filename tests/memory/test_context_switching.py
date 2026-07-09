import unittest
from typing import Any
from dataclasses import dataclass
from app.memory.context_resolver import ContextResolver

@dataclass
class DummyWorkingMemory:
    active_company: str

class TestContextSwitching(unittest.TestCase):
    def setUp(self):
        self.resolver = ContextResolver()

    def test_explicit_company_beats_active_context(self):
        wm = DummyWorkingMemory(active_company="Steel Door")
        res = self.resolver.resolve(explicit_company="Driving Test Success Limited", working_memory=wm)
        self.assertEqual(res.company, "Driving Test Success Limited")
        self.assertEqual(res.source, "explicit_message")

    def test_reply_context_beats_generic_active_context(self):
        wm = DummyWorkingMemory(active_company="Steel Door")
        res = self.resolver.resolve(reply_company="Driving Test note", working_memory=wm)
        self.assertEqual(res.company, "Driving Test note")
        self.assertEqual(res.source, "reply_context")

    def test_current_message_new_company_creates_new_app(self):
        wm = DummyWorkingMemory(active_company="Steel Door")
        res = self.resolver.resolve(explicit_company="Another Company", working_memory=wm, message_text="this is a new application")
        self.assertTrue(res.is_new_application)
        self.assertEqual(res.company, "Another Company")
        self.assertEqual(res.source, "explicit_message")

    def test_correction_flow(self):
        wm = DummyWorkingMemory(active_company="Wrong Company")
        res = self.resolver.resolve(explicit_company="Right Company", working_memory=wm, message_text="wrong company, it is for Right Company")
        self.assertTrue(res.is_correction)
        self.assertEqual(res.company, "Right Company")
        self.assertEqual(res.source, "explicit_message")

    def test_ambiguous_target_asks_user(self):
        wm = DummyWorkingMemory(active_company=None)
        res = self.resolver.resolve(explicit_company=None, working_memory=wm, message_text="new application for them")
        self.assertTrue(res.is_new_application)
        self.assertTrue(res.needs_clarification)
        self.assertIsNone(res.company)

    def test_resolve_company_conflict(self):
        company, status = self.resolver.resolve_company(extracted_company="Driving Test", active_company="Steel Door")
        self.assertEqual(company, "Driving Test")
        self.assertEqual(status, "conflict")

if __name__ == '__main__':
    unittest.main()
