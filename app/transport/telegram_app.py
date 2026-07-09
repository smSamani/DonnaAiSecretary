import logging
from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage

logger = logging.getLogger(__name__)

class TelegramApp:
    def __init__(self, token: str, allowed_user_ids: str, agent=None, delivery=None, agent_timeout_seconds: float = 30.0):
        self.token = token
        self.agent = agent
        self.delivery = delivery
        self.agent_timeout_seconds = agent_timeout_seconds
        self._handlers_registered = False
        self._polling_started = False
        
        try:
            self.allowed_users = [int(uid.strip()) for uid in allowed_user_ids.split(",") if uid.strip()]
        except ValueError:
            logger.error("Failed to parse allowed user IDs. Must be integers.")
            self.allowed_users = []
            
        self.bot = Bot(
            token=self.token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML)
        )
        self.dp = Dispatcher(storage=MemoryStorage())
        
        self.dp.startup.register(self.on_startup)
        self.dp.shutdown.register(self.on_shutdown)

    def register_handlers(self):
        if self._handlers_registered:
            return
        from app.transport.telegram_handlers import router as message_router
        from app.transport.telegram_callbacks import router as callback_router
        # Inject kwargs to dispatcher so both message and callback handlers can
        # resolve agent/delivery/allowed_users/agent_timeout_seconds via **kwargs.
        self.dp["agent"] = self.agent
        self.dp["delivery"] = self.delivery
        self.dp["allowed_users"] = self.allowed_users
        self.dp["agent_timeout_seconds"] = self.agent_timeout_seconds
        # Message handlers first, then the callback (inline-button) router.
        # The callback router carries the F.data.startswith("agent:") filter used
        # by Confirm/Cancel/Mark Done inline buttons; without it the callback_query
        # updates are silently dropped by aiogram.
        self.dp.include_router(message_router)
        if callback_router is not None:
            self.dp.include_router(callback_router)
        self._handlers_registered = True

    def validate_runtime_config(self):
        if not self.token:
            raise ValueError("TELEGRAM_BOT_TOKEN is required before polling starts.")
        if not self.allowed_users:
            raise ValueError("ALLOWED_TELEGRAM_USER_IDS must contain at least one valid Telegram user ID.")
        if self.agent_timeout_seconds <= 0:
            raise ValueError("Telegram agent timeout must be greater than zero.")

    async def on_startup(self):
        logger.info(
            "Starting Telegram Bot in polling mode. allowed_user_count=%s one_poller_required=True",
            len(self.allowed_users),
        )
        import asyncio
        for attempt in range(3):
            try:
                await self.bot.delete_webhook(drop_pending_updates=True)
                logger.info("Webhook cleanup completed before polling.")
                return
            except Exception as e:
                logger.warning("Failed to delete webhook before polling (attempt %s/3).", attempt + 1)
                if attempt == 2:
                    logger.error("Startup network failure: could not delete webhook.")
                else:
                    await asyncio.sleep(2)

    async def on_shutdown(self):
        logger.info("Shutting down Telegram Bot")
        try:
            await self.bot.session.close()
        except Exception:
            logger.warning("Telegram bot session close failed during shutdown.")

    async def start_polling(self):
        self.validate_runtime_config()
        if self._polling_started:
            raise RuntimeError("Polling is already running for this TelegramApp instance.")
        self._polling_started = True
        self.register_handlers()
        try:
            await self.dp.start_polling(self.bot)
        finally:
            self._polling_started = False
