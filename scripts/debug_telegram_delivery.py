import asyncio
import os
import sys

# Ensure app is importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

async def main():
    try:
        from app.agent.result import AgentResult
        from app.transport.telegram_delivery import TelegramDelivery
        from aiogram import Bot
        from aiogram.client.default import DefaultBotProperties
        from aiogram.enums import ParseMode
        from app.config import load_config
    except ImportError as e:
        print(f"Imports missing: {e}")
        return

    config = load_config()
    if not config.telegram_bot_token:
        print("No telegram bot token")
        return
    if os.getenv("RUN_REAL_TELEGRAM_DELIVERY") != "1":
        print("Telegram delivery debug skipped; set RUN_REAL_TELEGRAM_DELIVERY=1 to send a real test message.")
        return

    print("Running REAL Telegram Delivery Debug Script")
    bot = Bot(token=config.telegram_bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    delivery = TelegramDelivery(bot)
    
    target_chat_id = config.allowed_telegram_user_ids.split(',')[0]
    
    print(f"Test 1: Simple message to {target_chat_id}")
    try:
        await delivery.deliver(target_chat_id, AgentResult(success=True, response_text="Sandbox E2E Test: Telegram Bot is active and delivery works!"))
        print("Success!")
    except Exception as e:
        print(f"Failed to deliver: {e}")
        
    await bot.session.close()

if __name__ == '__main__':
    asyncio.run(main())
