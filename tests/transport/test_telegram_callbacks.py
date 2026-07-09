import unittest
from unittest.mock import AsyncMock, MagicMock
import asyncio

try:
    from aiogram.types import CallbackQuery, User, Message, Chat
    from app.agent.request import AgentRequest
    from app.agent.result import AgentResult
    from app.transport.telegram_callbacks import handle_agent_callback
    AIOGRAM_AVAILABLE = True
except ImportError:
    AIOGRAM_AVAILABLE = False

@unittest.skipUnless(AIOGRAM_AVAILABLE, "aiogram not installed")
class TestTelegramCallbacks(unittest.IsolatedAsyncioTestCase):
    async def test_callback_unauthorized(self):
        cb = AsyncMock(spec=CallbackQuery)
        cb.from_user = MagicMock(spec=User)
        cb.from_user.id = 999
        cb.answer = AsyncMock()
        
        await handle_agent_callback(cb, allowed_users=[123])
        cb.answer.assert_called_once_with("Unauthorized", show_alert=True)
        
    async def test_callback_invalid_format(self):
        cb = AsyncMock(spec=CallbackQuery)
        cb.from_user = MagicMock(spec=User)
        cb.from_user.id = 123
        cb.data = "agent:rem" # too short
        cb.answer = AsyncMock()
        
        await handle_agent_callback(cb, allowed_users=[123])
        cb.answer.assert_called_once_with("Invalid callback format")

    async def test_callback_authorized(self):
        cb = AsyncMock(spec=CallbackQuery)
        cb.from_user = MagicMock(spec=User)
        cb.from_user.id = 123
        cb.from_user.language_code = "en"
        cb.answer = AsyncMock()
        cb.message = MagicMock(spec=Message)
        cb.message.chat = MagicMock(spec=Chat)
        cb.message.chat.id = 456
        cb.message.message_id = 789
        cb.data = "agent:int:confirm:t1"
        
        mock_agent = AsyncMock()
        mock_agent.handle.return_value = AgentResult(success=True, response_text="Done")
        
        mock_delivery = AsyncMock()
        
        await handle_agent_callback(
            cb, 
            allowed_users=[123], 
            agent=mock_agent, 
            delivery=mock_delivery
        )
        
        mock_agent.handle.assert_called_once()
        req = mock_agent.handle.call_args[0][0]
        self.assertIsInstance(req, AgentRequest)
        self.assertEqual(req.user_id, "123")
        self.assertEqual(req.input_type, "callback")
        self.assertEqual(req.text, "yes")
        self.assertEqual(req.metadata["callback_domain"], "int")
        self.assertEqual(req.metadata["callback_action"], "confirm")
        self.assertEqual(req.metadata["callback_target_id"], "t1")
        self.assertEqual(req.metadata["resume_thread_id"], "t1")
        self.assertEqual(req.metadata["resume_intent"], "create_reminder")
        self.assertEqual(req.metadata["pending_callback_action"], "confirm")
        
        mock_delivery.deliver.assert_called_once_with("456", mock_agent.handle.return_value)
        cb.answer.assert_called_once()

    async def test_cancel_callback_resumes_pending_reminder(self):
        cb = AsyncMock(spec=CallbackQuery)
        cb.from_user = MagicMock(spec=User)
        cb.from_user.id = 123
        cb.from_user.language_code = "en"
        cb.answer = AsyncMock()
        cb.message = MagicMock(spec=Message)
        cb.message.chat = MagicMock(spec=Chat)
        cb.message.chat.id = 456
        cb.message.message_id = 789
        cb.data = "agent:int:cancel:t1"
        
        mock_agent = AsyncMock()
        mock_agent.handle.return_value = AgentResult(success=True, response_text="Done — I won't set that reminder.")
        mock_delivery = AsyncMock()
        
        await handle_agent_callback(
            cb,
            allowed_users=[123],
            agent=mock_agent,
            delivery=mock_delivery,
        )
        
        req = mock_agent.handle.call_args[0][0]
        self.assertEqual(req.text, "cancel")
        self.assertEqual(req.metadata["resume_thread_id"], "t1")
        self.assertEqual(req.metadata["resume_intent"], "create_reminder")
        self.assertEqual(req.metadata["pending_callback_action"], "cancel")
        cb.answer.assert_called_once()

    async def test_reminder_action_callback_carries_target_id(self):
        cb = AsyncMock(spec=CallbackQuery)
        cb.from_user = MagicMock(spec=User)
        cb.from_user.id = 123
        cb.from_user.language_code = "en"
        cb.answer = AsyncMock()
        cb.message = MagicMock(spec=Message)
        cb.message.chat = MagicMock(spec=Chat)
        cb.message.chat.id = 456
        cb.message.message_id = 789
        cb.data = "agent:rem:done:r1"

        mock_agent = AsyncMock()
        mock_agent.handle.return_value = AgentResult(success=True, response_text="Done")
        mock_delivery = AsyncMock()

        await handle_agent_callback(
            cb,
            allowed_users=[123],
            agent=mock_agent,
            delivery=mock_delivery,
        )

        req = mock_agent.handle.call_args[0][0]
        self.assertEqual(req.text, "mark done")
        self.assertEqual(req.metadata["callback_domain"], "rem")
        self.assertEqual(req.metadata["callback_action"], "done")
        self.assertEqual(req.metadata["callback_target_id"], "r1")
        self.assertEqual(req.metadata["callback_reminder_id"], "r1")
        cb.answer.assert_called_once()

if __name__ == '__main__':
    unittest.main()
