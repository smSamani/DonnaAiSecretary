import pytest

from app.ai.donna_planner import DonnaPlan
from app.graphs.donna_graph import create_donna_graph_test_harness


FIXED_NOW_LOCAL = "2026-07-07T09:00:00+01:00"


class PlannerAdapter:
    def __init__(self, plan):
        self.plan_value = plan
        self.calls = 0

    async def plan(self, text, **kwargs):
        self.calls += 1
        return self.plan_value


@pytest.mark.asyncio
async def test_graph_planner_rejects_unknown_dynamic_tool_request():
    planner = PlannerAdapter(
        {
            "action_type": "hack_database",
            "confidence": 0.99,
            "normalized_language": "en",
            "requires_tool": True,
            "allowed_tool_or_workflow": "hack_database",
        }
    )
    harness = create_donna_graph_test_harness(now_local=FIXED_NOW_LOCAL, planner=planner)

    result = await harness.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="unknown-tool-1",
        text="please do the special database thing",
    )

    assert planner.calls == 1
    assert result.state["action_type"] == "unsupported"
    assert result.tool_calls == []
    assert result.created_reminders == []


@pytest.mark.asyncio
async def test_graph_planner_low_confidence_routes_to_safe_clarification_without_tools():
    planner = PlannerAdapter(
        DonnaPlan(
            action_type="create_reminder",
            confidence=0.2,
            normalized_language="en",
            user_intent_summary="Unclear reminder-like request.",
            requires_tool=True,
            allowed_tool_or_workflow="create_reminder",
        )
    )
    harness = create_donna_graph_test_harness(now_local=FIXED_NOW_LOCAL, planner=planner)

    result = await harness.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="low-confidence-1",
        text="maybe something later",
    )

    assert result.state["action_type"] == "unsupported"
    assert result.tool_calls == []
    assert result.created_reminders == []
    assert "one more detail" in result.final_response.lower()


@pytest.mark.asyncio
async def test_graph_planner_state_includes_messages_and_safe_context_snapshot():
    planner = PlannerAdapter(
        DonnaPlan(
            action_type="conversational_response",
            confidence=0.9,
            normalized_language="en",
            user_intent_summary="Reply context question.",
            has_enough_information=True,
        )
    )
    harness = create_donna_graph_test_harness(now_local=FIXED_NOW_LOCAL, planner=planner)

    result = await harness.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="context-1",
        text="What did you mean?",
        reply_to_message_id="bot-1",
        reply_text="I said Steel Door may have an analyst opening next month.",
        reply_from_bot=True,
    )

    assert result.state["messages"][-1]["role"] == "user"
    assert result.state["messages"][-1]["content"] == "What did you mean?"
    assert result.state["planner_context"]["reply_context"]["reply_from_bot"] is True
    assert "pending_workflow" not in result.state["planner_context"]["memory_snapshot"]


@pytest.mark.asyncio
async def test_graph_planner_can_select_allowlisted_list_inventory_tool():
    planner = PlannerAdapter(
        DonnaPlan(
            action_type="list_inventory",
            confidence=0.92,
            normalized_language="en",
            user_intent_summary="List open applications.",
            has_enough_information=True,
            requires_tool=True,
            allowed_tool_or_workflow="list_inventory",
        )
    )
    harness = create_donna_graph_test_harness(now_local=FIXED_NOW_LOCAL, planner=planner)

    result = await harness.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="list-planner-1",
        text="show my open applications",
    )

    assert planner.calls == 1
    assert result.state["action_type"] == "list_inventory"
    assert result.tool_calls[0]["name"] == "list_inventory"
    assert result.state["observations"][0]["tool"] == "list_inventory"
    assert "Open applications" in result.final_response
