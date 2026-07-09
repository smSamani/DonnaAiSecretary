import unittest
from unittest.mock import AsyncMock, MagicMock
import asyncio

try:
    from aiogram.types import Message, User, Chat
    from app.agent.request import AgentRequest
    from app.transport.telegram_handlers import handle_text_message
    AIOGRAM_AVAILABLE = True
except ImportError:
    AIOGRAM_AVAILABLE = False

@unittest.skipUnless(AIOGRAM_AVAILABLE, "aiogram not installed")
class TestReplyContext(unittest.IsolatedAsyncioTestCase):
    async def test_reply_metadata_extracted(self):
        msg = AsyncMock(spec=Message)
        msg.from_user = MagicMock(spec=User)
        msg.from_user.id = 123
        msg.from_user.language_code = "en"
        msg.chat = MagicMock(spec=Chat)
        msg.chat.id = 456
        msg.message_id = 789
        msg.text = "Yes"
        
        reply_msg = MagicMock(spec=Message)
        reply_msg.message_id = 700
        reply_msg.text = "Some long bot message..."
        reply_msg.from_user = MagicMock(spec=User)
        reply_msg.from_user.is_bot = True
        
        msg.reply_to_message = reply_msg
        
        mock_agent = AsyncMock()
        mock_delivery = AsyncMock()
        
        await handle_text_message(
            msg, 
            allowed_users=[123], 
            agent=mock_agent, 
            delivery=mock_delivery
        )
        
        mock_agent.handle.assert_called_once()
        req: AgentRequest = mock_agent.handle.call_args[0][0]
        
        self.assertEqual(req.reply_to_message_id, "700")
        self.assertEqual(req.reply_summary, "Some long bot message...")
        self.assertEqual(req.reply_text, "Some long bot message...")
        self.assertEqual(req.reply_metadata["reply_from_bot"], True)

if __name__ == '__main__':
    unittest.main()
