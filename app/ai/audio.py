"""Voice/audio transcription via Gemini (gemini-flash-lite-latest).

Telegram voice notes arrive as OGG/OPUS. We send the audio inline to the same Gemini
flash-lite model used elsewhere and ask for a verbatim transcription, then feed that text
into the normal agent flow. Best-effort: any failure returns "" so the caller degrades to
asking the user to type instead.
"""
import base64
import logging
from typing import Optional

logger = logging.getLogger(__name__)

_TRANSCRIBE_INSTRUCTION = (
    "Transcribe this voice message verbatim in its original language "
    "(it may be Persian, Finglish, or English). Return ONLY the transcription text, "
    "with no commentary, labels, or quotation marks."
)


def _flatten_content(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                parts.append(str(item.get("text", "")))
            else:
                parts.append(str(item))
        return " ".join(p for p in parts if p)
    return str(content or "")


async def transcribe_audio(audio_bytes: bytes, mime_type: str, config) -> str:
    """Return the transcription of audio_bytes, or "" on any failure."""
    if not audio_bytes or config is None:
        return ""
    try:
        from langchain_core.messages import HumanMessage
        from app.ai.llm_factory import get_conversational_llm

        llm = get_conversational_llm(config)  # gemini-flash-lite-latest
        b64 = base64.b64encode(audio_bytes).decode("utf-8")
        message = HumanMessage(
            content=[
                {"type": "text", "text": _TRANSCRIBE_INSTRUCTION},
                {"type": "media", "mime_type": mime_type or "audio/ogg", "data": b64},
            ]
        )
        result = await llm.ainvoke([message])
        return _flatten_content(getattr(result, "content", result)).strip()
    except Exception:
        logger.warning("Audio transcription failed safely.")
        return ""
