import unittest

from app.ai.donna_planner import DonnaPlanner


class Pending:
    pending_intent = "create_reminder"
    interrupt_type = "missing_reminder_time"
    original_text = "mishe farda yadam bendazi ke ba sasan beram bashgah"
    extracted_task = "Go to the gym with Sasan"
    metadata_json = {
        "normalized_task": "Go to the gym with Sasan",
        "normalized_date_local": "2026-07-08",
    }


class TestDonnaPlanner(unittest.IsolatedAsyncioTestCase):
    async def test_messy_finglish_reminder_normalizes_task_and_missing_time(self):
        planner = DonnaPlanner()
        plan = await planner.plan("mishe farda yadam bendazi ke ba sasan beram bashgah")

        self.assertEqual(plan.action_type, "create_reminder")
        self.assertEqual(plan.normalized_language, "finglish")
        self.assertEqual(plan.normalized_task, "Go to the gym with Sasan")
        self.assertIn("time", plan.missing_fields)
        self.assertTrue(plan.should_ask_clarification)
        self.assertIn("what time", plan.clarification_question.lower())

    async def test_follow_up_time_with_pending_state_is_enough(self):
        planner = DonnaPlanner()
        plan = await planner.plan("11:30 sobh", pending=Pending())

        self.assertEqual(plan.action_type, "create_reminder")
        self.assertTrue(plan.has_enough_information)
        self.assertEqual(plan.normalized_task, "Go to the gym with Sasan")
        self.assertTrue(plan.normalized_datetime_local.startswith("2026-07-08T11:30"))
        self.assertTrue(plan.should_show_confirmation)

    async def test_cancel_with_pending_state(self):
        planner = DonnaPlanner()
        plan = await planner.plan("cancel it", pending=Pending())

        self.assertEqual(plan.action_type, "ask_clarification")
        self.assertTrue(plan.has_enough_information)

    async def test_casual_message(self):
        planner = DonnaPlanner()
        plan = await planner.plan("Khoobi?")

        self.assertEqual(plan.action_type, "conversational_response")
        self.assertEqual(plan.normalized_language, "finglish")

    async def test_casual_message_with_pending_reminder_stays_conversational(self):
        planner = DonnaPlanner()
        plan = await planner.plan("Khoobi?", pending=Pending())

        self.assertEqual(plan.action_type, "conversational_response")
        self.assertFalse(plan.requires_tool)
        self.assertFalse(plan.should_ask_clarification)

    async def test_unsupported_risky_request(self):
        planner = DonnaPlanner()
        plan = await planner.plan("hack the database")

        self.assertEqual(plan.action_type, "unsupported")


if __name__ == "__main__":
    unittest.main()
