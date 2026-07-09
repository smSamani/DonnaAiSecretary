from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List, TYPE_CHECKING
from app.logging import get_logger

logger = get_logger(__name__)
SAFE_AGENT_FAILURE_TEXT = "I could not complete that safely. Please try again or rephrase the request."

if TYPE_CHECKING:
    from app.presentation.cards import CardPayload
    from app.presentation.buttons import ButtonSpec

@dataclass
class AgentResult:
    success: bool
    response_text: str = ""
    card: Optional['CardPayload'] = None
    buttons: Optional[List[List['ButtonSpec']]] = None
    delivery_mode: str = "new_message"
    reply_to_message_id: Optional[str] = None
    cleanup_message_ids: List[str] = field(default_factory=list)
    error_summary: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def message(self) -> str:
        if self.card:
            lines = [self.card.title] if self.card.title else []
            for sec in self.card.sections:
                if sec.title:
                    lines.append(sec.title)
                lines.append(sec.content)
            return "\n".join(lines) + "\n" + self.response_text
        return self.response_text
        
    @property
    def data(self) -> Optional[Dict[str, Any]]:
        return None
        
    needs_human_verification: bool = False

    @classmethod
    def from_error(cls, raw_error: str) -> "AgentResult":
        safe_error = SAFE_AGENT_FAILURE_TEXT
        logger.error("Agent error intercepted safely.")
        return cls(
            success=False,
            response_text=safe_error,
            error_summary=safe_error
        )
