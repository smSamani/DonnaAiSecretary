import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.graphs.donna_graph import create_donna_graph_test_harness


FIXED_NOW_LOCAL = "2026-07-07T09:00:00+01:00"
EXPECTED_TOMORROW = "2026-07-08"
NORMALIZED_GYM_TASK = "Go to the gym with Sasan"


def _harness(checkpointer):
    return create_donna_graph_test_harness(
        now_local=FIXED_NOW_LOCAL,
        checkpointer=checkpointer,
    )


def test_donna_graph_thread_id_is_safe_for_postgres_saver_limit():
    checkpointer = InMemorySaver()
    harness = _harness(checkpointer)
    long_key = "user-" + ("x" * 500) + ":chat-" + ("y" * 500)

    config = harness._graph_config_for_thread(long_key)
    thread_id = config["configurable"]["thread_id"]

    assert thread_id.startswith("donna:")
    assert len(thread_id) <= 255


@pytest.mark.asyncio
async def test_checkpoint_restores_pending_reminder_without_db_index():
    checkpointer = InMemorySaver()

    first = await _harness(checkpointer).handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-1",
        text="mishe farda yadam bendazi ke ba sasan beram bashgah",
    )

    assert first.pending_workflow["normalized_task"] == NORMALIZED_GYM_TASK
    assert first.pending_workflow["workflow_id"] == "user-1_chat-1"
    assert first.pending_workflow["graph_thread_id"] == "user-1_chat-1"
    assert "time" in first.pending_workflow["missing_fields"]
    assert "what time" in first.final_response.lower()

    second = await _harness(checkpointer).handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-2",
        text="11:30 sobh",
    )

    assert second.pending_workflow["workflow_id"] == first.pending_workflow["workflow_id"]
    assert second.pending_workflow["normalized_datetime_local"].startswith(f"{EXPECTED_TOMORROW}T11:30")
    assert second.state["approval_required"] is True
    assert "what time" not in second.final_response.lower()


@pytest.mark.asyncio
async def test_checkpoint_confirm_and_duplicate_confirm_are_safe_without_db_index():
    checkpointer = InMemorySaver()

    await _harness(checkpointer).handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-1",
        text="mishe farda yadam bendazi ke ba sasan beram bashgah",
    )
    pending = await _harness(checkpointer).handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-2",
        text="11:30 sobh",
    )
    workflow_id = pending.pending_workflow["workflow_id"]

    confirmed = await _harness(checkpointer).handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="confirm-1",
        callback_action="confirm",
        callback_payload={"workflow_id": workflow_id},
    )

    assert confirmed.pending_workflow["status"] == "completed"
    assert len(confirmed.created_reminders) == 1
    assert confirmed.created_reminders[0]["task"] == NORMALIZED_GYM_TASK
    assert "Reminder set" in confirmed.final_response

    duplicate = await _harness(checkpointer).handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="confirm-duplicate",
        callback_action="confirm",
        callback_payload={"workflow_id": workflow_id},
    )

    assert duplicate.pending_workflow["status"] == "completed"
    assert len(duplicate.created_reminders) == 1
    assert duplicate.created_reminders[0]["id"] == confirmed.created_reminders[0]["id"]
    assert "already set" in duplicate.final_response.lower()
