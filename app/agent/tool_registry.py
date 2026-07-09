from typing import Dict, List, Optional
from app.agent.tool_definition import ToolDefinition

class ToolRegistry:
    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}
        
    def register(self, tool: ToolDefinition) -> None:
        valid_names = {
            "ReadApplicationMemory",
            "SearchContext",
            "SaveApplicationNote",
            "CreateReminder",
            "ReminderAction",
            "ViewContext",
            "ListOpenApplications",
            "ListReminders"
        }
        if tool.name not in valid_names:
            raise ValueError(f"Unknown tool name: {tool.name}. Refusing dynamic tool invention.")
        self._tools[tool.name] = tool
        
    def get_tool(self, name: str) -> Optional[ToolDefinition]:
        return self._tools.get(name)
        
    def list_by_intent(self, intent: str) -> List[ToolDefinition]:
        return [t for t in self._tools.values() if intent in t.supported_intents]
