import pytest
from app.agent.result import AgentResult
from app.transport.telegram_delivery import TelegramDelivery

@pytest.mark.asyncio
async def test_telegram_delivery_conversational_response():
    class DummyBot:
        def __init__(self):
            self.last_sent = None
            
        async def send_message(self, chat_id, text, **kwargs):
            self.last_sent = text
            
        async def delete_message(self, chat_id, message_id):
            pass
            
        async def edit_message_text(self, chat_id, message_id, text, **kwargs):
            pass
    
    bot = DummyBot()
    delivery = TelegramDelivery(bot)
    
    # Simulate a conversational response
    result = AgentResult(success=True, response_text="Hello, how can I help you today?")
    await delivery.deliver("12345", result)
    
    assert bot.last_sent == "Hello, how can I help you today?"
