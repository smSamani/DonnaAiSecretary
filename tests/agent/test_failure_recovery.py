import logging

import pytest

from app.agent.jobhunter_agent import JobHunterAgent
from app.agent.request import AgentRequest
from app.agent.result import AgentResult


class ExplodingRouter:
    async def route_async(self, text):
        raise RuntimeError("DATABASE_URL=postgresql://admin-user:password-value@example.invalid/db")


class CountingRunner:
    def __init__(self):
        self.calls = 0

    async def start(self, state):
        self.calls += 1
        return "completed", "thread", {"resolved_context": {"company": "Should Not Run"}}


@pytest.mark.asyncio
async def test_router_failure_returns_safe_response_without_tool_execution(caplog):
    runner = CountingRunner()
    agent = JobHunterAgent(save_note_runner=runner, router=ExplodingRouter(), use_donna_graph=False)
    request = AgentRequest(user_id="u1", chat_id="c1", message_id="m1", text="save this note")

    with caplog.at_level(logging.ERROR):
        result = await agent.handle(request)

    assert result.success
    assert result.metadata["needs_clarification"] is True
    assert result.metadata["intent"] == "unsupported"
    assert runner.calls == 0
    assert "password" not in result.response_text
    assert "DATABASE_URL" not in caplog.text
    assert "password" not in caplog.text


def test_agent_result_from_error_logs_safe_summary_only(caplog):
    # Fake key split across literals so no contiguous AIza-key appears in source (secret scanners);
    # the runtime value still exercises the AIza redaction pattern.
    raw_error = "Traceback (most recent call last): GEMINI_API_KEY_1=" + "AIza" + "abcdefghijklmnopqrstuvwxyz123456"

    with caplog.at_level(logging.ERROR):
        result = AgentResult.from_error(raw_error)

    assert not result.success
    assert result.response_text == "I could not complete that safely. Please try again or rephrase the request."
    assert "Traceback" not in result.response_text
    assert "AIza" not in caplog.text
    assert "Traceback" not in caplog.text
