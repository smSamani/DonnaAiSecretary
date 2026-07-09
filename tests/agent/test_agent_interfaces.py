import unittest
from app.agent.request import AgentRequest
from app.agent.result import AgentResult
from app.agent.tool_definition import ToolDefinition

class TestAgentInterfaces(unittest.TestCase):
    def test_agent_request_creation(self):
        req = AgentRequest(user_id="123", chat_id="456", message_id="789", text="hello")
        self.assertEqual(req.user_id, "123")
        self.assertEqual(req.text, "hello")
        self.assertIsNone(req.reply_to_message_id)

    def test_agent_result_creation(self):
        res = AgentResult(success=True, response_text="done")
        self.assertTrue(res.success)
        self.assertEqual(res.message, "done")
        self.assertIsNone(res.data)
        self.assertFalse(res.needs_human_verification)

    def test_tool_definition(self):
        tool = ToolDefinition(name="MyTool", description="Does something")
        self.assertEqual(tool.name, "MyTool")
        self.assertEqual(tool.supported_intents, [])

if __name__ == '__main__':
    unittest.main()
