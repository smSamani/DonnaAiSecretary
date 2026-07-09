import unittest
from unittest.mock import AsyncMock, patch, MagicMock

try:
    import aiogram
    from app.transport.telegram_app import TelegramApp
    AIOGRAM_AVAILABLE = True
except ImportError:
    AIOGRAM_AVAILABLE = False


@unittest.skipUnless(AIOGRAM_AVAILABLE, "aiogram not installed")
class TestTelegramApp(unittest.IsolatedAsyncioTestCase):
    async def test_initialization(self):
        app = TelegramApp(token="123456:ABCdef", allowed_user_ids="123, 456")
        self.assertEqual(app.token, "123456:ABCdef")
        self.assertEqual(app.allowed_users, [123, 456])
        
    async def test_initialization_invalid_users(self):
        app = TelegramApp(token="123456:ABCdef", allowed_user_ids="123, abc")
        self.assertEqual(app.allowed_users, [])

    async def test_startup_hook_deletes_webhook(self):
        app = TelegramApp(token="123456:ABCdef", allowed_user_ids="123")
        app.bot.delete_webhook = AsyncMock()
        
        await app.on_startup()
        app.bot.delete_webhook.assert_called_once_with(drop_pending_updates=True)

    async def test_shutdown_hook_closes_session(self):
        app = TelegramApp(token="123456:ABCdef", allowed_user_ids="123")
        app.bot.session.close = AsyncMock()
        
        await app.on_shutdown()
        app.bot.session.close.assert_called_once()
        
    @patch("aiogram.Dispatcher.start_polling", new_callable=AsyncMock)
    async def test_start_polling(self, mock_start_polling):
        app = TelegramApp(token="123456:ABCdef", allowed_user_ids="123")
        app.register_handlers = MagicMock()
        
        await app.start_polling()
        app.register_handlers.assert_called_once()
        mock_start_polling.assert_called_once_with(app.bot)

    async def test_register_handlers_registers_callback_router(self):
        # Regression: inline Confirm/Cancel buttons emit callback_data under the
        # "agent:" namespace (app/presentation/buttons.py) and are handled by
        # telegram_callbacks.router with the F.data.startswith("agent:") filter.
        # If that router is not registered with the Dispatcher, callback_query
        # updates are silently dropped and buttons appear dead.
        from app.transport.telegram_handlers import router as message_router
        from app.transport.telegram_callbacks import router as callback_router

        app = TelegramApp(token="123456:ABCdef", allowed_user_ids="123")
        app.register_handlers()

        sub_routers = app.dp.sub_routers
        self.assertTrue(any(r is message_router for r in sub_routers))
        self.assertIsNotNone(callback_router)
        self.assertTrue(any(r is callback_router for r in sub_routers))
        # Dispatcher kwargs injected for handler resolution via **kwargs.
        self.assertIs(app.dp["agent"], app.agent)
        self.assertIs(app.dp["delivery"], app.delivery)
        self.assertEqual(app.dp["allowed_users"], app.allowed_users)
        self.assertEqual(app.dp["agent_timeout_seconds"], app.agent_timeout_seconds)
        self.assertTrue(app._handlers_registered)

        before_count = len(app.dp.sub_routers)
        app.register_handlers()
        self.assertEqual(len(app.dp.sub_routers), before_count)
        self.assertEqual(sum(1 for r in app.dp.sub_routers if r is message_router), 1)
        self.assertEqual(sum(1 for r in app.dp.sub_routers if r is callback_router), 1)

if __name__ == "__main__":
    unittest.main()
