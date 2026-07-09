import unittest
from unittest.mock import AsyncMock, MagicMock
import asyncio

try:
    from aiogram import Bot
    from app.agent.result import AgentResult
    from app.transport.telegram_delivery import TelegramDelivery
    AIOGRAM_AVAILABLE = True
except ImportError:
    AIOGRAM_AVAILABLE = False

@unittest.skipUnless(AIOGRAM_AVAILABLE, "aiogram not installed")
class TestTelegramDelivery(unittest.IsolatedAsyncioTestCase):
    async def test_deliver_new_message(self):
        bot = AsyncMock(spec=Bot)
        delivery = TelegramDelivery(bot)
        
        result = AgentResult(
            success=True,
            response_text="Hello",
            cleanup_message_ids=["10", "20"]
        )
        
        await delivery.deliver("123", result)
        
        self.assertEqual(bot.delete_message.call_count, 2)
        bot.send_message.assert_called_once_with(chat_id=123, text="Hello")

    async def test_deliver_error_summary(self):
        bot = AsyncMock(spec=Bot)
        delivery = TelegramDelivery(bot)
        
        result = AgentResult(
            success=False,
            error_summary="Something went wrong"
        )
        
        await delivery.deliver("123", result)
        bot.send_message.assert_called_once_with(chat_id=123, text="❌ Error: Something went wrong")
        
    async def test_deliver_edit_message(self):
        bot = AsyncMock(spec=Bot)
        delivery = TelegramDelivery(bot)
        
        result = AgentResult(
            success=True,
            response_text="Updated text",
            delivery_mode="edit_message"
        )
        
        await delivery.deliver("123", result, target_message_id="50")
        
        bot.edit_message_text.assert_called_once_with(
            chat_id=123,
            message_id=50,
            text="Updated text"
        )

if __name__ == '__main__':
    unittest.main()
