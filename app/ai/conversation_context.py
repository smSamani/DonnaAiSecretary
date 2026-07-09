import datetime
from typing import Dict, Any
from app.agent.request import AgentRequest

def build_conversational_context(request: AgentRequest) -> str:
    """
    Builds a safe, read-only context string for the conversational LLM.
    Does not execute DB writes, action tools, or broad memory queries.
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    
    # Safely extract any available metadata
    active_company = request.metadata.get("active_company", "None currently active")
    timezone = request.timezone or "UTC"
    
    context_lines = [
        "--- SYSTEM CONTEXT ---",
        f"Current Time (UTC): {now.isoformat()}",
        f"User Timezone: {timezone}",
        f"Active Focus/Company Context: {active_company}"
    ]
    
    if request.reply_text:
        is_bot = request.reply_metadata.get("reply_from_bot", False)
        sender = "YOU (the assistant)" if is_bot else "the user"
        context_lines.append(f"The user is replying directly to a previous message from {sender}.")
        context_lines.append(f"Replied-to message text: \"{request.reply_text}\"")

    context_lines.extend([
        "Capabilities: You can assist the user with job search strategy, write emails/messages, give advice, and chat naturally.",
        "Limitation: You do NOT have direct access to save notes or create reminders. If the user wants to save something or set a reminder, politely instruct them to ask you directly as a command (e.g. 'save note about X' or 'remind me tomorrow'), which will trigger the correct tools.",
        "----------------------"
    ])
    
    return "\n".join(context_lines)
