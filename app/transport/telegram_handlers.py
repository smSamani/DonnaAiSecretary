import logging
import asyncio
from typing import List
from aiogram import Router, F
from aiogram.types import Message

from app.agent.request import AgentRequest
from app.agent.result import AgentResult
from app.transport.telegram_types import TelegramDelivery

logger = logging.getLogger(__name__)
router = Router()
DEFAULT_AGENT_TIMEOUT_SECONDS = 30.0
SAFE_HANDLER_ERROR_TEXT = "I could not complete that safely. Please try again or rephrase the request."
SAFE_HANDLER_TIMEOUT_TEXT = "That took too long to complete safely. Please try again in a moment."

class StubAgent:
    async def handle(self, req: AgentRequest) -> AgentResult:
        return AgentResult(success=True, response_text=f"Echo: {req.text}")

default_agent = StubAgent()
default_delivery = TelegramDelivery()
default_allowed_users: List[int] = []

@router.message(F.text)
async def handle_text_message(message: Message, **kwargs):
    user_id_int = message.from_user.id
    auth_users = kwargs.get("allowed_users", default_allowed_users)
    
    if auth_users and user_id_int not in auth_users:
        logger.warning("Unauthorized Telegram text message rejected.")
        return

    reply_to_id = None
    reply_text = None
    reply_summary = None
    reply_metadata = {}
    if message.reply_to_message:
        reply_to_id = str(message.reply_to_message.message_id)
        reply_text = message.reply_to_message.text or message.reply_to_message.caption or ""
        reply_summary = reply_text[:100] if reply_text else "attachment"
        
        is_bot = getattr(message.reply_to_message.from_user, "is_bot", False)
        reply_metadata["reply_from_bot"] = is_bot
        reply_metadata["reply_kind"] = "text" if message.reply_to_message.text else "media"

    req = AgentRequest(
        user_id=str(user_id_int),
        chat_id=str(message.chat.id) if message.chat else "0",
        message_id=str(message.message_id),
        text=message.text,
        input_type="text",
        reply_to_message_id=reply_to_id,
        reply_text=reply_text,
        reply_summary=reply_summary,
        reply_metadata=reply_metadata,
        locale_hint=message.from_user.language_code,
        timezone=None, 
        metadata={}
    )

    agent = kwargs.get("agent", default_agent)
    delivery = kwargs.get("delivery", default_delivery)
    timeout_seconds = kwargs.get("agent_timeout_seconds", DEFAULT_AGENT_TIMEOUT_SECONDS)

    try:
        use_streaming = _streaming_enabled(kwargs, agent) and hasattr(agent, "stream_result")
        if use_streaming:
            result, stream = await asyncio.wait_for(agent.stream_result(req), timeout=timeout_seconds)
        else:
            result = await asyncio.wait_for(agent.handle(req), timeout=timeout_seconds)
            stream = None
    except asyncio.TimeoutError:
        logger.warning("Telegram text handler timed out.")
        result = AgentResult(success=False, response_text=SAFE_HANDLER_TIMEOUT_TEXT, error_summary=SAFE_HANDLER_TIMEOUT_TEXT)
        stream = None
    except Exception:
        logger.error("Telegram text handler failed safely.")
        result = AgentResult(success=False, response_text=SAFE_HANDLER_ERROR_TEXT, error_summary=SAFE_HANDLER_ERROR_TEXT)
        stream = None

    if (
        stream is not None
        and not result.buttons
        and not result.metadata.get("interrupt_type")
        and hasattr(delivery, "deliver_streaming")
    ):
        try:
            await delivery.deliver_streaming(str(message.chat.id), stream, final_result=result)
            return
        except Exception:
            logger.warning("Streaming handler delivery failed safely; falling back to normal delivery.")

    await delivery.deliver(str(message.chat.id), result)


def _streaming_enabled(kwargs, agent) -> bool:
    config = kwargs.get("config") or getattr(agent, "config", None)
    return getattr(config, "donna_streaming_enabled", False) is True
