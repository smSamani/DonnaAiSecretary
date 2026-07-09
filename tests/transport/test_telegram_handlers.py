import unittest
from unittest.mock import AsyncMock, MagicMock
import asyncio

try:
    import aiogram
    from aiogram.types import Message, User, Chat
    from app.agent.request import AgentRequest
    from app.agent.result import AgentResult
    from app.transport.telegram_handlers import handle_text_message
    AIOGRAM_AVAILABLE = True
except ImportError:
    AIOGRAM_AVAILABLE = False

@unittest.skipUnless(AIOGRAM_AVAILABLE, "aiogram not installed")
class TestTelegramHandlers(unittest.IsolatedAsyncioTestCase):
    async def test_text_handler_unauthorized(self):
        msg = AsyncMock(spec=Message)
        msg.from_user = MagicMock(spec=User)
        msg.from_user.id = 999
        
        await handle_text_message(msg, allowed_users=[123])
        
    async def test_text_handler_authorized(self):
        msg = AsyncMock(spec=Message)
        msg.from_user = MagicMock(spec=User)
        msg.from_user.id = 123
        msg.from_user.language_code = "en"
        msg.chat = MagicMock(spec=Chat)
        msg.chat.id = 456
        msg.message_id = 789
        msg.text = "Hello Agent"
        msg.reply_to_message = None
        
        mock_agent = AsyncMock()
        mock_agent.handle.return_value = AgentResult(success=True, response_text="Done")
        
        mock_delivery = AsyncMock()
        
        await handle_text_message(
            msg, 
            allowed_users=[123], 
            agent=mock_agent, 
            delivery=mock_delivery
        )
        
        mock_agent.handle.assert_called_once()
        req = mock_agent.handle.call_args[0][0]
        self.assertIsInstance(req, AgentRequest)
        self.assertEqual(req.user_id, "123")
        self.assertEqual(req.text, "Hello Agent")
        
        mock_delivery.deliver.assert_called_once_with("456", mock_agent.handle.return_value)

if __name__ == '__main__':
    unittest.main()
