import logging
import asyncio
from io import BytesIO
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

    await _run_agent_and_deliver(req, message, kwargs)


@router.message(F.voice | F.audio)
async def handle_voice_message(message: Message, **kwargs):
    user_id_int = message.from_user.id
    auth_users = kwargs.get("allowed_users", default_allowed_users)
    if auth_users and user_id_int not in auth_users:
        logger.warning("Unauthorized Telegram voice message rejected.")
        return

    delivery = kwargs.get("delivery", default_delivery)
    config = kwargs.get("config") or getattr(kwargs.get("agent", default_agent), "config", None)

    # Transcribe the voice/audio with Gemini, then treat it exactly like a text message.
    transcript = ""
    typing_bot = getattr(delivery, "bot", None)
    try:
        media = message.voice or message.audio
        mime = getattr(media, "mime_type", None) or "audio/ogg"
        buf = BytesIO()
        await message.bot.download(media, destination=buf)
        audio_bytes = buf.getvalue()
        if typing_bot is not None and message.chat is not None:
            try:
                await typing_bot.send_chat_action(chat_id=int(message.chat.id), action="typing")
            except Exception:
                pass
        from app.ai.audio import transcribe_audio
        transcript = await transcribe_audio(audio_bytes, mime, config)
    except Exception:
        logger.error("Voice message handling failed safely.")
        transcript = ""

    if not transcript.strip():
        if typing_bot is not None and message.chat is not None:
            await delivery.deliver(str(message.chat.id), AgentResult(
                success=False,
                response_text="I couldn't understand that voice message. Could you try again or type it?",
            ))
        return

    req = AgentRequest(
        user_id=str(user_id_int),
        chat_id=str(message.chat.id) if message.chat else "0",
        message_id=str(message.message_id),
        text=transcript,
        input_type="voice",
        reply_to_message_id=None,
        reply_text=None,
        reply_summary=None,
        reply_metadata={},
        locale_hint=message.from_user.language_code,
        timezone=None,
        metadata={"source": "voice"},
    )
    await _run_agent_and_deliver(req, message, kwargs)


async def _run_agent_and_deliver(req: AgentRequest, message: Message, kwargs: dict) -> None:
    agent = kwargs.get("agent", default_agent)
    delivery = kwargs.get("delivery", default_delivery)
    timeout_seconds = kwargs.get("agent_timeout_seconds", DEFAULT_AGENT_TIMEOUT_SECONDS)

    # Show a live "typing…" indicator while the agent thinks/uses tools, so the user knows
    # it is processing and not frozen. Auto-stops when the reply is ready.
    typing_stop = asyncio.Event()
    typing_task = None
    typing_bot = getattr(delivery, "bot", None)
    if typing_bot is not None and message.chat is not None:
        typing_task = asyncio.create_task(_keep_typing(typing_bot, message.chat.id, typing_stop))

    try:
        use_streaming = _streaming_enabled(kwargs, agent) and hasattr(agent, "stream_result")
        if use_streaming:
            result, stream = await asyncio.wait_for(agent.stream_result(req), timeout=timeout_seconds)
        else:
            result = await asyncio.wait_for(agent.handle(req), timeout=timeout_seconds)
            stream = None
    except asyncio.TimeoutError:
        logger.warning("Telegram handler timed out.")
        result = AgentResult(success=False, response_text=SAFE_HANDLER_TIMEOUT_TEXT, error_summary=SAFE_HANDLER_TIMEOUT_TEXT)
        stream = None
    except Exception:
        logger.error("Telegram handler failed safely.")
        result = AgentResult(success=False, response_text=SAFE_HANDLER_ERROR_TEXT, error_summary=SAFE_HANDLER_ERROR_TEXT)
        stream = None
    finally:
        typing_stop.set()
        if typing_task is not None:
            typing_task.cancel()
            try:
                await typing_task
            except BaseException:
                pass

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


async def _keep_typing(bot, chat_id, stop_event) -> None:
    """Send a Telegram 'typing…' chat action every few seconds until stop_event is set.

    Telegram clears the indicator after ~5s or when a message is sent, so we refresh it
    while the agent is working. All failures are swallowed — this is a best-effort hint.
    """
    try:
        while not stop_event.is_set():
            try:
                await bot.send_chat_action(chat_id=int(chat_id), action="typing")
            except Exception:
                return
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=4.0)
            except asyncio.TimeoutError:
                pass
    except asyncio.CancelledError:
        pass
