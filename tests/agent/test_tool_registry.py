import unittest
from app.agent.tool_definition import ToolDefinition
from app.agent.tool_registry import ToolRegistry

class TestToolRegistry(unittest.TestCase):
    def setUp(self):
        self.registry = ToolRegistry()

    def test_register_valid_tool(self):
        tool = ToolDefinition(name="SaveApplicationNote", description="Saves a note")
        self.registry.register(tool)
        fetched = self.registry.get_tool("SaveApplicationNote")
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.name, "SaveApplicationNote")

    def test_register_invalid_tool_fails(self):
        tool = ToolDefinition(name="HackTheMainframe", description="Invalid tool")
        with self.assertRaises(ValueError) as context:
            self.registry.register(tool)
        self.assertIn("Refusing dynamic tool invention", str(context.exception))

    def test_get_unknown_tool_returns_none(self):
        self.assertIsNone(self.registry.get_tool("UnknownTool"))

    def test_list_by_intent(self):
        tool1 = ToolDefinition(name="SaveApplicationNote", description="", supported_intents=["note"])
        tool2 = ToolDefinition(name="CreateReminder", description="", supported_intents=["reminder", "note"])
        self.registry.register(tool1)
        self.registry.register(tool2)
        
        note_tools = self.registry.list_by_intent("note")
        self.assertEqual(len(note_tools), 2)
        
        reminder_tools = self.registry.list_by_intent("reminder")
        self.assertEqual(len(reminder_tools), 1)
        self.assertEqual(reminder_tools[0].name, "CreateReminder")

if __name__ == '__main__':
    unittest.main()
