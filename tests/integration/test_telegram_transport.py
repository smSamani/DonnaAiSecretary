import unittest
from unittest.mock import AsyncMock, MagicMock
import asyncio

try:
    from aiogram.types import Message, User, Chat, CallbackQuery
    from aiogram import Bot
    from app.transport.telegram_handlers import handle_text_message
    from app.transport.telegram_callbacks import handle_agent_callback
    from app.transport.telegram_delivery import TelegramDelivery
    from app.agent.request import AgentRequest
    from app.agent.result import AgentResult
    AIOGRAM_AVAILABLE = True
except ImportError:
    AIOGRAM_AVAILABLE = False

@unittest.skipUnless(AIOGRAM_AVAILABLE, "aiogram not installed")
class TestTelegramIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_full_text_message_flow(self):
        msg = AsyncMock(spec=Message)
        msg.from_user = MagicMock(spec=User)
        msg.from_user.id = 123
        msg.from_user.language_code = "en"
        msg.chat = MagicMock(spec=Chat)
        msg.chat.id = 456
        msg.message_id = 789
        msg.text = "Hello Bot"
        msg.reply_to_message = None
        
        mock_agent = AsyncMock()
        mock_agent.handle.return_value = AgentResult(success=True, response_text="Hello Human")
        
        mock_delivery = AsyncMock()
        
        await handle_text_message(msg, allowed_users=[123], agent=mock_agent, delivery=mock_delivery)
        
        mock_agent.handle.assert_called_once()
        req: AgentRequest = mock_agent.handle.call_args[0][0]
        self.assertEqual(req.text, "Hello Bot")
        
        mock_delivery.deliver.assert_called_once()
        res: AgentResult = mock_delivery.deliver.call_args[0][1]
        self.assertEqual(res.response_text, "Hello Human")

    async def test_full_callback_flow(self):
        cb = AsyncMock(spec=CallbackQuery)
        cb.from_user = MagicMock(spec=User)
        cb.from_user.id = 123
        cb.from_user.language_code = "en"
        cb.message = MagicMock(spec=Message)
        cb.message.chat = MagicMock(spec=Chat)
        cb.message.chat.id = 456
        cb.message.message_id = 789
        cb.data = "agent:int:confirm:t1"
        cb.answer = AsyncMock()
        
        mock_agent = AsyncMock()
        mock_agent.handle.return_value = AgentResult(success=True, response_text="Confirmed")
        
        mock_delivery = AsyncMock()
        
        await handle_agent_callback(cb, allowed_users=[123], agent=mock_agent, delivery=mock_delivery)
        
        mock_agent.handle.assert_called_once()
        req: AgentRequest = mock_agent.handle.call_args[0][0]
        self.assertEqual(req.input_type, "callback")
        
        mock_delivery.deliver.assert_called_once()
        res: AgentResult = mock_delivery.deliver.call_args[0][1]
        self.assertEqual(res.response_text, "Confirmed")
        cb.answer.assert_called_once()

if __name__ == '__main__':
    unittest.main()
