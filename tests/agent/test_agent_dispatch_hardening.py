from types import SimpleNamespace

import pytest

from app.agent.jobhunter_agent import JobHunterAgent
from app.agent.request import AgentRequest
from app.ai.router import RouteResult
from typing import Optional


class FakeRouter:
    def __init__(self, intent: str, confidence: float = 1.0):
        self.intent = intent
        self.confidence = confidence

    async def route_async(self, text: str, routing_context: Optional[dict] = None) -> RouteResult:
        return RouteResult(intent=self.intent, confidence=self.confidence)


class FakeRunner:
    def __init__(self, final_state):
        self.final_state = final_state
        self.calls = 0

    async def start(self, state):
        self.calls += 1
        return "completed", "thread-1", self.final_state


class FakeListInventoryTool:
    def __init__(self):
        self.calls = 0

    async def execute(self, params):
        self.calls += 1
        return SimpleNamespace(
            success=True,
            jobs=[
                {
                    "company": "Steel Door",
                    "role": "Engineer",
                    "status": "Applied",
                }
            ],
        )


def request(text="Company\nSteel Door\nRole\nEngineer"):
    return AgentRequest(user_id="u1", chat_id="c1", message_id="m1", text=text)


@pytest.mark.asyncio
async def test_valid_save_note_routing_calls_save_runner():
    runner = FakeRunner({"resolved_context": {"company": "Steel Door"}})
    agent = JobHunterAgent(save_note_runner=runner, router=FakeRouter("save_note"), use_donna_graph=False)

    result = await agent.handle(request())

    assert result.success
    assert runner.calls == 1
    assert result.card.title


@pytest.mark.asyncio
async def test_valid_read_memory_routing_calls_read_runner():
    runner = FakeRunner(
        {
            "tool_result": {
                "success": True,
                "company_name": "Steel Door",
                "role_title": "Engineer",
                "facts": {},
                "open_reminders": [],
            }
        }
    )
    agent = JobHunterAgent(read_memory_runner=runner, router=FakeRouter("read_memory"), use_donna_graph=False)

    result = await agent.handle(request("What do we know about Steel Door?"))

    assert result.success
    assert runner.calls == 1
    assert result.card.title


@pytest.mark.asyncio
async def test_valid_create_reminder_routing_calls_create_runner():
    runner = FakeRunner(
        {
            "resolved_context": {"company": "Steel Door"},
            "tool_input": {"task": "Remind me to call Steel Door tomorrow at 10"},
            "tool_result": {
                "success": True,
                "reminder_id": "rem-1",
                "reminder_at_utc": "2026-07-07T10:00:00+00:00",
                "job_id": None,
            },
        }
    )
    agent = JobHunterAgent(create_reminder_runner=runner, router=FakeRouter("create_reminder"), use_donna_graph=False)

    result = await agent.handle(request("Remind me to call Steel Door tomorrow at 10"))

    assert result.success
    assert runner.calls == 1
    assert result.card.title


@pytest.mark.asyncio
async def test_valid_reminder_action_routing_calls_action_runner():
    runner = FakeRunner({"tool_result": {"success": True, "action_performed": "mark_done"}})
    agent = JobHunterAgent(reminder_action_runner=runner, router=FakeRouter("reminder_action"), use_donna_graph=False)

    result = await agent.handle(request("mark done"))

    assert result.success
    assert runner.calls == 1
    assert result.card.title


@pytest.mark.asyncio
async def test_valid_list_inventory_routing_calls_known_tool():
    tool = FakeListInventoryTool()
    agent = JobHunterAgent(list_inventory_tool=tool, router=FakeRouter("list_inventory"), use_donna_graph=False)

    result = await agent.handle(request("List my open applications"))

    assert result.success
    assert tool.calls == 1
    assert "Steel Door" in result.message


@pytest.mark.asyncio
async def test_unknown_llm_intent_maps_to_unsupported_without_tool_call():
    runner = FakeRunner({"resolved_context": {"company": "Steel Door"}})
    agent = JobHunterAgent(save_note_runner=runner, router=FakeRouter("unknown"), use_donna_graph=False)

    result = await agent.handle(request())

    assert result.success
    assert result.metadata["intent"] == "unsupported"
    assert runner.calls == 0
    assert "Unsupported" in result.card.title


@pytest.mark.asyncio
async def test_low_confidence_returns_clarification_without_tool_call():
    runner = FakeRunner({"resolved_context": {"company": "Steel Door"}})
    agent = JobHunterAgent(save_note_runner=runner, router=FakeRouter("save_note", confidence=0.2), use_donna_graph=False)

    result = await agent.handle(request())

    assert result.success
    assert result.metadata["needs_clarification"] is True
    assert runner.calls == 0
    assert "clarify" in result.message.lower()


@pytest.mark.asyncio
async def test_ambiguous_user_message_returns_clarification_without_tool_call():
    runner = FakeRunner({"resolved_context": {"company": "Steel Door"}})
    agent = JobHunterAgent(save_note_runner=runner, router=FakeRouter("save_note", confidence=0.4), use_donna_graph=False)

    result = await agent.handle(request("that one"))

    assert result.success
    assert result.metadata["needs_clarification"] is True
    assert runner.calls == 0


@pytest.mark.asyncio
async def test_malicious_random_intent_maps_to_unsupported_without_tool_call():
    runner = FakeRunner({"resolved_context": {"company": "Steel Door"}})
    agent = JobHunterAgent(save_note_runner=runner, router=FakeRouter("hack_database"), use_donna_graph=False)

    result = await agent.handle(request())

    assert result.success
    assert result.metadata["intent"] == "unsupported"
    assert runner.calls == 0
    assert "Unsupported" in result.card.title


@pytest.mark.asyncio
async def test_unsupported_request_does_not_call_any_tool_or_graph():
    save_runner = FakeRunner({"resolved_context": {"company": "Steel Door"}})
    read_runner = FakeRunner({"tool_result": {"success": True}})
    create_runner = FakeRunner({"tool_result": {"success": True}})
    action_runner = FakeRunner({"tool_result": {"success": True}})
    list_tool = FakeListInventoryTool()
    agent = JobHunterAgent(
        save_note_runner=save_runner,
        read_memory_runner=read_runner,
        create_reminder_runner=create_runner,
        reminder_action_runner=action_runner,
        list_inventory_tool=list_tool,
        router=FakeRouter("unsupported"),
        use_donna_graph=False,
    )

    result = await agent.handle(request("launch missiles"))

    assert result.success
    assert result.metadata["intent"] == "unsupported"
    assert save_runner.calls == 0
    assert read_runner.calls == 0
    assert create_runner.calls == 0
    assert action_runner.calls == 0
    assert list_tool.calls == 0
