from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
import uuid
from app.presentation.buttons import ButtonSpec

@dataclass
class CardSection:
    title: Optional[str] = None
    content: str = ""

@dataclass
class CardPayload:
    title: str
    subtitle: Optional[str] = None
    sections: List[CardSection] = field(default_factory=list)
    footer: Optional[str] = None
    style: str = "default"
    related_job_id: Optional[uuid.UUID] = None
    related_reminder_id: Optional[uuid.UUID] = None
    related_action_id: Optional[uuid.UUID] = None
    buttons: List[List[ButtonSpec]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
