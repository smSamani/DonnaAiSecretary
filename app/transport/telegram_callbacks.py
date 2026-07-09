import logging
import asyncio
from typing import List

try:
    from aiogram import Router, F
    from aiogram.types import CallbackQuery
    AIOGRAM_AVAILABLE = True
except ImportError:
    AIOGRAM_AVAILABLE = False
    Router = object
    F = object
    CallbackQuery = object

from app.agent.request import AgentRequest
from app.agent.result import AgentResult
from app.transport.telegram_handlers import DEFAULT_AGENT_TIMEOUT_SECONDS, SAFE_HANDLER_ERROR_TEXT, SAFE_HANDLER_TIMEOUT_TEXT

logger = logging.getLogger(__name__)

if AIOGRAM_AVAILABLE:
    router = Router()
else:
    router = None

async def handle_agent_callback(callback: CallbackQuery, **kwargs):
    user_id_int = callback.from_user.id
    try:
        from app.transport.telegram_handlers import default_allowed_users
    except ImportError:
        default_allowed_users = []
        
    auth_users = kwargs.get("allowed_users", default_allowed_users)
    
    if auth_users and user_id_int not in auth_users:
        logger.warning("Unauthorized Telegram callback rejected.")
        await callback.answer("Unauthorized", show_alert=True)
        return

    data = callback.data
    parts = data.split(":")
    if len(parts) < 4:
        logger.warning(f"Invalid callback data format: {data}")
        await callback.answer("Invalid callback format")
        return

    domain = parts[1]
    action = parts[2]
    target_id = parts[3]
    
    metadata = {
        "callback_domain": domain,
        "callback_action": action,
        "callback_target_id": target_id,
        "callback_data_raw": data
    }
    
    text_mapping = {
        "int:confirm": "yes",
        "int:cancel": "cancel",
        "appr:approve": "confirm",
        "appr:reject": "cancel",
        "appr:confirmdelete": "confirm",
        "rem:done": "mark done",
        "rem:edit_time": "edit time",
        "rem:cancel": "cancel reminder",
        "ctx:job": "view context"
    }

    text = text_mapping.get(f"{domain}:{action}", action)
    if domain == "int" and action in {"confirm", "cancel"}:
        metadata["resume_thread_id"] = target_id
        metadata["resume_intent"] = "create_reminder"
        metadata["pending_callback_action"] = action
    elif domain == "appr":
        # Generalized bounded-agent write approval (TASK 008).
        # approve/confirmdelete -> the agent's "confirm" (execute); reject -> "cancel".
        metadata["resume_thread_id"] = target_id
        metadata["pending_callback_action"] = "confirm" if action in {"approve", "confirmdelete"} else "cancel"
    elif domain == "rem":
        metadata["callback_reminder_id"] = target_id

    req = AgentRequest(
        user_id=str(user_id_int),
        chat_id=str(callback.message.chat.id) if callback.message else "0",
        message_id=str(callback.message.message_id) if callback.message else "0",
        text=text,
        input_type="callback",
        reply_to_message_id=None,
        reply_summary=None,
        locale_hint=callback.from_user.language_code,
        timezone=None, 
        metadata=metadata
    )

    try:
        from app.transport.telegram_handlers import default_agent, default_delivery
    except ImportError:
        default_agent = None
        default_delivery = None
        
    agent = kwargs.get("agent", default_agent)
    delivery = kwargs.get("delivery", default_delivery)
    timeout_seconds = kwargs.get("agent_timeout_seconds", DEFAULT_AGENT_TIMEOUT_SECONDS)

    if agent and delivery:
        try:
            result = await asyncio.wait_for(agent.handle(req), timeout=timeout_seconds)
        except asyncio.TimeoutError:
            logger.warning("Telegram callback handler timed out.")
            result = AgentResult(success=False, response_text=SAFE_HANDLER_TIMEOUT_TEXT, error_summary=SAFE_HANDLER_TIMEOUT_TEXT)
        except Exception:
            logger.error("Telegram callback handler failed safely.")
            result = AgentResult(success=False, response_text=SAFE_HANDLER_ERROR_TEXT, error_summary=SAFE_HANDLER_ERROR_TEXT)
        if callback.message:
            await delivery.deliver(str(callback.message.chat.id), result)
    
    await callback.answer()

if router:
    router.callback_query(F.data.startswith("agent:"))(handle_agent_callback)
