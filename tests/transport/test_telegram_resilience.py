import unittest
from unittest.mock import AsyncMock, patch, MagicMock
import asyncio

try:
    from aiogram import Bot
    from app.transport.telegram_app import TelegramApp
    from app.transport.telegram_delivery import TelegramDelivery
    from app.agent.result import AgentResult
    AIOGRAM_AVAILABLE = True
except ImportError:
    AIOGRAM_AVAILABLE = False

@unittest.skipUnless(AIOGRAM_AVAILABLE, "aiogram not installed")
class TestTelegramResilience(unittest.IsolatedAsyncioTestCase):
    async def test_startup_retry(self):
        app = TelegramApp("123456:ABCdef", "123")
        app.bot = AsyncMock(spec=Bot)
        
        # Make delete_webhook fail twice then succeed
        app.bot.delete_webhook.side_effect = [Exception("Network Error"), Exception("Timeout"), None]
        
        with patch('asyncio.sleep', new_callable=AsyncMock) as mock_sleep:
            await app.on_startup()
            self.assertEqual(app.bot.delete_webhook.call_count, 3)
            self.assertEqual(mock_sleep.call_count, 2)
            
    async def test_delivery_retry(self):
        bot = AsyncMock(spec=Bot)
        delivery = TelegramDelivery(bot)
        
        bot.send_message.side_effect = [Exception("Network Error"), None]
        
        res = AgentResult(success=True, response_text="Test retry")
        with patch('asyncio.sleep', new_callable=AsyncMock) as mock_sleep:
            await delivery.deliver("123", res)
            
            self.assertEqual(bot.send_message.call_count, 2)
            self.assertEqual(mock_sleep.call_count, 1)
            
    async def test_delivery_fallback_on_final_failure(self):
        bot = AsyncMock(spec=Bot)
        delivery = TelegramDelivery(bot)
        
        bot.send_message.side_effect = Exception("Permanent Error")
        
        res = AgentResult(success=True, response_text="Test fallback")
        with patch('asyncio.sleep', new_callable=AsyncMock):
            await delivery.deliver("123", res)
            
            # send_message should have been called 3 times from the retry loop
            # and 1 more time for the error fallback message
            self.assertEqual(bot.send_message.call_count, 4)
            # The last call should be the fallback message
            bot.send_message.assert_called_with(chat_id=123, text="❌ An internal error occurred while delivering the response.")

if __name__ == '__main__':
    unittest.main()
