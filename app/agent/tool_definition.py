from dataclasses import dataclass, field
from typing import List, Callable, Any, Optional

@dataclass
class ToolDefinition:
    name: str
    description: str
    supported_intents: List[str] = field(default_factory=list)
    handler: Optional[Callable[..., Any]] = None
