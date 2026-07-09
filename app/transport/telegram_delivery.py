import logging
import asyncio
import time
from typing import Optional, List

try:
    from aiogram import Bot
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    from aiogram.exceptions import TelegramAPIError
    AIOGRAM_AVAILABLE = True
except ImportError:
    AIOGRAM_AVAILABLE = False
    Bot = object
    InlineKeyboardMarkup = object
    InlineKeyboardButton = object

from app.agent.result import AgentResult

logger = logging.getLogger(__name__)

class TelegramDelivery:
    def __init__(self, bot: Bot):
        self.bot = bot

    def _format_card(self, card) -> str:
        lines = []
        if card.title:
            lines.append(f"<b>{card.title}</b>")
        if card.subtitle:
            lines.append(f"<i>{card.subtitle}</i>")
        if card.title or card.subtitle:
            lines.append("")
            
        for sec in card.sections:
            if sec.title:
                lines.append(f"<b>{sec.title}</b>")
            if sec.content:
                lines.append(sec.content)
            lines.append("")
            
        if card.footer:
            lines.append(f"<i>{card.footer}</i>")
            
        return "\n".join(lines).strip()

    def _build_markup(self, buttons_spec) -> Optional[InlineKeyboardMarkup]:
        if not AIOGRAM_AVAILABLE or not buttons_spec:
            return None
        kb = []
        for row in buttons_spec:
            kb_row = []
            for btn in row:
                if btn.validate():
                    kb_row.append(InlineKeyboardButton(text=btn.text, callback_data=btn.callback_data))
            if kb_row:
                kb.append(kb_row)
        if not kb:
            return None
        return InlineKeyboardMarkup(inline_keyboard=kb)

    async def deliver(self, chat_id: str, result: AgentResult, target_message_id: Optional[str] = None) -> None:
        if not AIOGRAM_AVAILABLE:
            return

        for msg_id in result.cleanup_message_ids:
            if msg_id == target_message_id and result.delivery_mode == "edit_message":
                continue 
            try:
                await self.bot.delete_message(chat_id=int(chat_id), message_id=int(msg_id))
            except Exception:
                logger.warning("Failed to delete Telegram cleanup message safely.")

        text = result.response_text
        if result.error_summary:
            text = f"❌ Error: {result.error_summary}"
        elif result.card:
            card_text = self._format_card(result.card)
            if text:
                text = f"{text}\n\n{card_text}"
            else:
                text = card_text
                
        if not text:
            logger.warning("Empty text and card. Nothing to send.")
            return

        kwargs = {}
        if result.buttons:
            markup = self._build_markup(result.buttons)
            if markup:
                kwargs["reply_markup"] = markup
        elif result.card and result.card.buttons:
            markup = self._build_markup(result.card.buttons)
            if markup:
                kwargs["reply_markup"] = markup

        try:
            import asyncio
            for attempt in range(3):
                try:
                    if result.delivery_mode == "edit_message" and target_message_id:
                        await self.bot.edit_message_text(
                            chat_id=int(chat_id),
                            message_id=int(target_message_id),
                            text=text,
                            **kwargs
                        )
                    else:
                        if result.reply_to_message_id:
                            kwargs["reply_to_message_id"] = int(result.reply_to_message_id)
                        await self.bot.send_message(chat_id=int(chat_id), text=text, **kwargs)
                    break
                except Exception as e:
                    error_text = str(e)
                    if "Message is not modified" in error_text:
                        break
                    if attempt == 2:
                        raise
                    await asyncio.sleep(1)
        except Exception:
            logger.error("Telegram delivery failed safely.")
            try:
                await self.bot.send_message(chat_id=int(chat_id), text="❌ An internal error occurred while delivering the response.")
            except Exception:
                logger.error("Telegram fallback delivery failed safely.")

    async def deliver_streaming(
        self,
        chat_id: str,
        stream,
        *,
        final_result: Optional[AgentResult] = None,
        buttons=None,
        min_interval_seconds: float = 1.0,
        min_chars: int = 80,
    ) -> None:
        if not AIOGRAM_AVAILABLE:
            return

        placeholder = None
        accumulated = ""
        last_sent = ""
        # Seed from stream start so the interval throttle is measured from t=0. Initializing
        # to 0.0 made `now - last_edit` (monotonic uptime) always exceed min_interval, forcing
        # an unconditional first-chunk edit regardless of the throttle settings.
        last_edit = time.monotonic()
        fallback_result = final_result or AgentResult(success=True, response_text="")

        try:
            placeholder = await self.bot.send_message(chat_id=int(chat_id), text="…")
            message_id = int(getattr(placeholder, "message_id"))
            last_edit = time.monotonic()

            async for chunk in stream:
                accumulated += str(chunk or "")
                now = time.monotonic()
                should_edit = (
                    accumulated
                    and accumulated != last_sent
                    and (
                        len(accumulated) - len(last_sent) >= min_chars
                        or now - last_edit >= min_interval_seconds
                    )
                )
                if should_edit:
                    edited = await self._safe_edit_stream_message(
                        chat_id=chat_id,
                        message_id=message_id,
                        text=accumulated,
                    )
                    if edited:
                        last_sent = accumulated
                        last_edit = now

            final_text = accumulated or fallback_result.response_text or SAFE_STREAMING_EMPTY_TEXT
            final_buttons = buttons if buttons is not None else fallback_result.buttons
            kwargs = {}
            markup = self._build_markup(final_buttons)
            if markup:
                kwargs["reply_markup"] = markup
            await self._safe_edit_stream_message(
                chat_id=chat_id,
                message_id=message_id,
                text=final_text,
                raise_on_error=True,
                **kwargs,
            )
        except Exception:
            logger.warning("Streaming delivery failed safely; falling back to normal delivery.")
            if accumulated and not fallback_result.response_text:
                fallback_result.response_text = accumulated
            await self.deliver(chat_id, fallback_result)

    async def _safe_edit_stream_message(self, *, chat_id: str, message_id: int, text: str, raise_on_error: bool = False, **kwargs) -> bool:
        try:
            await self.bot.edit_message_text(
                chat_id=int(chat_id),
                message_id=int(message_id),
                text=text,
                **kwargs,
            )
            return True
        except Exception as exc:
            error_text = str(exc)
            if "Message is not modified" in error_text:
                return False
            if "retry after" in error_text.lower() or "too many requests" in error_text.lower():
                await asyncio.sleep(1)
                return False
            if raise_on_error:
                raise
            logger.warning("Streaming edit skipped safely.")
            return False


SAFE_STREAMING_EMPTY_TEXT = "Done."
