from dataclasses import dataclass, field
from typing import Optional, Dict, Any

@dataclass
class AgentRequest:
    user_id: str
    chat_id: str
    message_id: str
    text: str
    input_type: str = "text"
    reply_to_message_id: Optional[str] = None
    reply_text: Optional[str] = None
    reply_summary: Optional[str] = None
    reply_metadata: Dict[str, Any] = field(default_factory=dict)
    locale_hint: Optional[str] = None
    timezone: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
