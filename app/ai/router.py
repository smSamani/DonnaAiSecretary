import logging
from typing import Optional
from pydantic import BaseModel, Field, field_validator
from langchain_core.prompts import PromptTemplate
from app.config import Config
from app.ai.llm_factory import get_routing_llm

logger = logging.getLogger(__name__)

ALLOWED_ROUTER_INTENTS = {
    "save_note",
    "read_memory",
    "create_reminder",
    "reminder_action",
    "list_inventory",
    "unsupported",
    "conversational_response",
}

class RouteResult(BaseModel):
    intent: str = Field(description="The classified intent of the user.")
    confidence: float = Field(description="Confidence score between 0.0 and 1.0")

    @field_validator("intent")
    @classmethod
    def validate_intent(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        if normalized == "unknown":
            return "unsupported"
        if normalized not in ALLOWED_ROUTER_INTENTS:
            return "unsupported"
        return normalized

def build_router_chain(config: Config):
    llm = get_routing_llm(config)
    structured_llm = llm.with_structured_output(RouteResult)
    
    prompt = PromptTemplate.from_template(
        """You are a routing assistant for an AI secretary named Donna.
Classify the user's message into one of the following intents:
- save_note: The user explicitly wants to save or note down information about a company, person, job, or general note. (e.g., "save this", "note this", "remember that I applied")
- read_memory: The user is asking a specific question about saved memory/companies (e.g., "what do we know about Steel Door?", "did I apply there?").
- create_reminder: The user wants to be reminded to do something in the future (e.g., "remind me tomorrow").
- reminder_action: The user is marking a reminder as done, cancelled, or deleted (e.g., "mark done", "I finished the task", or simply replying "done" to a reminder card).
- list_inventory: The user wants a list of open applications, reminders, or job-hunting inventory.
- conversational_response: The user is casually chatting, greeting, asking for general advice (e.g. job search help), asking for writing help, or asking general questions. (e.g., "salam chetori?", "how are you?", "can you help me prepare for an interview?", "what can you do?", or replying to your previous text message).
- unsupported: The user asks for something impossible, malicious, or unsafe.

Reply Context (if the user is replying to a specific message):
{routing_context}

User message:
{message}
"""
    )
    
    return prompt | structured_llm

class AgentRouter:
    def __init__(self, config: Config):
        self.chain = build_router_chain(config)
        
    async def route_async(self, text: str, routing_context: Optional[dict] = None) -> RouteResult:
        try:
            # Format the routing context into a string
            rc_str = "None"
            if routing_context:
                parts = []
                if routing_context.get("has_reply_context"):
                    parts.append("User is replying to a message.")
                if routing_context.get("reply_from_bot"):
                    parts.append("The message being replied to was sent by YOU (the bot).")
                summary = routing_context.get("reply_summary")
                if summary:
                    parts.append(f"Replied message summary: '{summary}'")
                
                if parts:
                    rc_str = " ".join(parts)
            
            return await self.chain.ainvoke({"message": text, "routing_context": rc_str})
        except Exception:
            logger.error("Routing failed safely.")
            return RouteResult(intent="unsupported", confidence=0.0)
