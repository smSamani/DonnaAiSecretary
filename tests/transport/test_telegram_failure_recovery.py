import logging
from unittest.mock import AsyncMock

import pytest

try:
    from aiogram import Bot

    from app.agent.result import AgentResult
    from app.transport.telegram_delivery import TelegramDelivery

    AIOGRAM_AVAILABLE = True
except ImportError:
    AIOGRAM_AVAILABLE = False


pytestmark = pytest.mark.skipif(not AIOGRAM_AVAILABLE, reason="aiogram not installed")


@pytest.mark.asyncio
async def test_telegram_send_failure_logs_safely_and_does_not_raise(caplog):
    bot = AsyncMock(spec=Bot)
    bot.send_message.side_effect = RuntimeError(
        "send failed TELEGRAM_BOT_TOKEN=raw-token postgresql://admin-user:password-value@example.invalid/db"
    )
    delivery = TelegramDelivery(bot)
    result = AgentResult(success=True, response_text="Hello")

    with caplog.at_level(logging.ERROR):
        await delivery.deliver("123", result)

    assert bot.send_message.call_count == 4
    assert "raw-token" not in caplog.text
    assert "password" not in caplog.text
    assert "postgresql://" not in caplog.text
    assert "Telegram delivery failed safely." in caplog.text
    assert "Telegram fallback delivery failed safely." in caplog.text


@pytest.mark.asyncio
async def test_telegram_cleanup_failure_logs_safely_and_continues(caplog):
    bot = AsyncMock(spec=Bot)
    bot.delete_message.side_effect = RuntimeError("delete failed DATABASE_URL=postgresql://admin-user:password-value@example.invalid/db")
    delivery = TelegramDelivery(bot)
    result = AgentResult(success=True, response_text="Hello", cleanup_message_ids=["10"])

    with caplog.at_level(logging.WARNING):
        await delivery.deliver("123", result)

    bot.send_message.assert_called_once_with(chat_id=123, text="Hello")
    assert "password" not in caplog.text
    assert "DATABASE_URL" not in caplog.text
    assert "cleanup message safely" in caplog.text
