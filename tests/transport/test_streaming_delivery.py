from types import SimpleNamespace

import pytest

from app.agent.request import AgentRequest
from app.agent.result import AgentResult
from app.presentation.buttons import ButtonSpec
from app.transport.telegram_delivery import TelegramDelivery
from app.transport.telegram_handlers import handle_text_message


class FakeBot:
    def __init__(self, fail_edit=False):
        self.sent = []
        self.edits = []
        self.fail_edit = fail_edit

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append({"chat_id": chat_id, "text": text, "kwargs": kwargs})
        return SimpleNamespace(message_id=len(self.sent))

    async def edit_message_text(self, chat_id, message_id, text, **kwargs):
        if self.fail_edit:
            raise RuntimeError("simulated edit failure")
        self.edits.append(
            {"chat_id": chat_id, "message_id": message_id, "text": text, "kwargs": kwargs}
        )
        return SimpleNamespace(message_id=message_id)


async def stream_chunks(chunks):
    for chunk in chunks:
        yield chunk


@pytest.mark.asyncio
async def test_streaming_delivery_placeholder_progressive_edits_and_final_buttons():
    bot = FakeBot()
    delivery = TelegramDelivery(bot)
    buttons = [[ButtonSpec(text="Confirm", callback_data="agent:int:confirm:u_c")]]

    await delivery.deliver_streaming(
        "123",
        stream_chunks(["Hello ", "world", "!"]),
        final_result=AgentResult(success=True, response_text="Hello world!", buttons=buttons),
        min_interval_seconds=999,
        min_chars=6,
    )

    assert bot.sent[0]["text"] == "…"
    assert len(bot.edits) >= 2
    assert bot.edits[-1]["text"] == "Hello world!"
    assert "reply_markup" in bot.edits[-1]["kwargs"]
    assert {edit["message_id"] for edit in bot.edits} == {1}


@pytest.mark.asyncio
async def test_streaming_delivery_coalesces_rapid_chunks():
    bot = FakeBot()
    delivery = TelegramDelivery(bot)

    await delivery.deliver_streaming(
        "123",
        stream_chunks(["a", "b", "c", "d", "e"]),
        final_result=AgentResult(success=True, response_text="abcde"),
        min_interval_seconds=999,
        min_chars=999,
    )

    assert len(bot.edits) == 1
    assert bot.edits[0]["text"] == "abcde"


@pytest.mark.asyncio
async def test_streaming_delivery_edit_error_falls_back_to_final_send():
    bot = FakeBot(fail_edit=True)
    delivery = TelegramDelivery(bot)

    await delivery.deliver_streaming(
        "123",
        stream_chunks(["final text"]),
        final_result=AgentResult(success=True, response_text="final text"),
        min_interval_seconds=0,
        min_chars=1,
    )

    assert bot.sent[0]["text"] == "…"
    assert bot.sent[-1]["text"] == "final text"


class FakeAgent:
    def __init__(self):
        self.config = SimpleNamespace(donna_streaming_enabled=False)
        self.handle_calls = 0
        self.stream_calls = 0

    async def handle(self, req: AgentRequest):
        self.handle_calls += 1
        return AgentResult(success=True, response_text="normal")

    async def stream_result(self, req: AgentRequest):
        self.stream_calls += 1
        return AgentResult(success=True, response_text="streamed"), stream_chunks(["streamed"])


class FakeDelivery:
    def __init__(self):
        self.delivered = []
        self.streamed = []

    async def deliver(self, chat_id, result):
        self.delivered.append((chat_id, result.response_text))

    async def deliver_streaming(self, chat_id, stream, final_result=None):
        self.streamed.append((chat_id, final_result.response_text))


def fake_message(text="hello"):
    return SimpleNamespace(
        text=text,
        message_id=10,
        chat=SimpleNamespace(id=123),
        from_user=SimpleNamespace(id=42, language_code="en"),
        reply_to_message=None,
    )


@pytest.mark.asyncio
async def test_handler_flag_off_uses_non_streaming_delivery():
    agent = FakeAgent()
    delivery = FakeDelivery()

    await handle_text_message(
        fake_message(),
        agent=agent,
        delivery=delivery,
        allowed_users=[],
        config=agent.config,
    )

    assert agent.handle_calls == 1
    assert agent.stream_calls == 0
    assert delivery.delivered == [("123", "normal")]
    assert delivery.streamed == []


@pytest.mark.asyncio
async def test_handler_flag_on_uses_streaming_for_plain_final_answer():
    agent = FakeAgent()
    agent.config.donna_streaming_enabled = True
    delivery = FakeDelivery()

    await handle_text_message(
        fake_message(),
        agent=agent,
        delivery=delivery,
        allowed_users=[],
        config=agent.config,
    )

    assert agent.handle_calls == 0
    assert agent.stream_calls == 1
    assert delivery.streamed == [("123", "streamed")]
    assert delivery.delivered == []
