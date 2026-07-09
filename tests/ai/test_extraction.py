import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from app.ai.extraction import ApplicationExtraction, ApplicationExtractor


class TestApplicationExtractionModel(unittest.TestCase):
    def test_valid_payload_backward_compatible(self):
        extraction = ApplicationExtraction(
            company_name="Steel Door",
            confidence=0.9,
            role_title="Backend Developer",
            key_requirements=["Python", "PostgreSQL"],
            evidence=["User mentioned python", "User mentioned db"],
        )
        self.assertEqual(extraction.company_name, "Steel Door")
        self.assertEqual(extraction.confidence, 0.9)
        self.assertEqual(extraction.role_title, "Backend Developer")
        self.assertEqual(len(extraction.key_requirements), 2)
        self.assertEqual(extraction.user_strengths, [])  # list type preserved

    def test_invalid_confidence_low(self):
        with self.assertRaises(ValueError):
            ApplicationExtraction(company_name="A", confidence=-0.1)

    def test_invalid_confidence_high(self):
        with self.assertRaises(ValueError):
            ApplicationExtraction(company_name="A", confidence=1.1)


class TestDeterministicExtractor(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # No LLM -> deterministic path.
        self.extractor = ApplicationExtractor()

    async def test_deterministic_extract_job_description_company_and_role(self):
        text = "Software Engineer position at Google. Remote role. Requirements: Python, SQL."
        ex = await self.extractor.extract(text)
        self.assertTrue(ex.is_job_application)
        self.assertEqual(ex.company_name, "Google")
        self.assertEqual(ex.role_title, "Software Engineer")
        self.assertEqual(ex.work_mode, "remote")

    async def test_deterministic_extract_follow_up_event_type(self):
        text = "I emailed Steel Door to follow up on my application."
        ex = await self.extractor.extract(text)
        self.assertEqual(ex.event_type, "follow_up_email")
        self.assertEqual(ex.company_name, "Steel Door")
        self.assertTrue(ex.is_job_application)

    async def test_deterministic_extract_next_week_date(self):
        now_local = datetime(2026, 7, 9, 10, 0, tzinfo=ZoneInfo("Europe/London"))
        text = "Call them back next week about the analyst role."
        ex = await self.extractor.extract(text, now_local=now_local, timezone="Europe/London")
        self.assertEqual(ex.next_action_at_local, "2026-07-16")

    async def test_casual_text_is_not_job_application(self):
        ex = await self.extractor.extract("salam khoobi? che khabar")
        self.assertFalse(ex.is_job_application)
        self.assertIsNone(ex.company_name)
        self.assertEqual(ex.normalized_language, "finglish")

    async def test_extractor_never_throws_on_garbage_input(self):
        for garbage in ["", "   ", "!@#$%^&*()", "😀😀😀", "x" * 5000, "12345 67890"]:
            ex = await self.extractor.extract(garbage)
            self.assertIsInstance(ex, ApplicationExtraction)


if __name__ == "__main__":
    unittest.main()
