import sys

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.graphs.donna_graph import create_donna_graph_test_harness


pytestmark = pytest.mark.skipif(
    sys.version_info < (3, 11),
    reason="Native DonnaGraph interrupt validation requires Python 3.11+.",
)


FIXED_NOW_LOCAL = "2026-07-07T09:00:00+01:00"
NORMALIZED_GYM_TASK = "Go to the gym with Sasan"


def _harness(checkpointer):
    return create_donna_graph_test_harness(
        now_local=FIXED_NOW_LOCAL,
        checkpointer=checkpointer,
    )


@pytest.mark.asyncio
async def test_native_interrupt_resume_confirm_and_duplicate_confirm_under_py311():
    checkpointer = InMemorySaver()

    first = await _harness(checkpointer).handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="native-msg-1",
        text="mishe farda yadam bendazi ke ba sasan beram bashgah",
    )

    assert first.state["interrupt_type"] == "missing_reminder_time"
    assert first.state["interrupt_payload"]["type"] == "missing_reminder_time"
    assert first.pending_workflow["workflow_id"] == "user-1_chat-1"
    assert first.pending_workflow["normalized_task"] == NORMALIZED_GYM_TASK
    assert first.pending_workflow["missing_fields"] == ["time"]
    assert "what time" in first.final_response.lower()

    second = await _harness(checkpointer).handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="native-msg-2",
        text="11:30 sobh",
    )

    assert second.state["interrupt_type"] == "reminder_confirmation"
    assert second.state["interrupt_payload"]["type"] == "reminder_confirmation"
    assert second.state["interrupt_payload"]["allowed_decisions"] == ["approve", "reject"]
    assert second.pending_workflow["workflow_id"] == first.pending_workflow["workflow_id"]
    assert second.pending_workflow["status"] == "awaiting_confirmation"
    assert second.pending_workflow["normalized_task"] == NORMALIZED_GYM_TASK
    assert second.pending_workflow["normalized_datetime_local"].startswith("2026-07-08T11:30")
    assert second.state["approval_required"] is True
    assert "should i save it" in second.final_response.lower()

    confirmed = await _harness(checkpointer).handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="native-confirm-1",
        callback_action="confirm",
        callback_payload={"workflow_id": second.pending_workflow["workflow_id"]},
    )

    assert confirmed.pending_workflow["status"] == "completed"
    assert len(confirmed.created_reminders) == 1
    assert confirmed.created_reminders[0]["task"] == NORMALIZED_GYM_TASK
    assert "Reminder set" in confirmed.final_response

    duplicate = await _harness(checkpointer).handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="native-confirm-duplicate",
        callback_action="confirm",
        callback_payload={"workflow_id": second.pending_workflow["workflow_id"]},
    )

    assert duplicate.pending_workflow["status"] == "completed"
    assert len(duplicate.created_reminders) == 1
    assert duplicate.created_reminders[0]["id"] == confirmed.created_reminders[0]["id"]
    assert "already set" in duplicate.final_response.lower()


@pytest.mark.asyncio
async def test_pending_missing_time_does_not_capture_casual_message_under_py311():
    checkpointer = InMemorySaver()
    harness = _harness(checkpointer)

    first = await harness.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="native-casual-1",
        text="mishe farda yadam bendazi ke ba sasan beram bashgah",
    )

    assert first.pending_workflow["missing_fields"] == ["time"]

    casual = await harness.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="native-casual-2",
        text="khoobi?",
    )

    assert casual.state["action_type"] == "conversational_response"
    assert casual.tool_calls == []
    assert casual.created_reminders == []
    assert "what time" not in casual.final_response.lower()
