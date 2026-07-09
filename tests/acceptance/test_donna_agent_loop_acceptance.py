from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

import pytest


FIXED_NOW_LOCAL = "2026-07-07T09:00:00+01:00"
EXPECTED_TOMORROW = "2026-07-08"
NORMALIZED_GYM_TASK = "Go to the gym with Sasan"

LEAK_TERMS = (
    "Needs clarification",
    "missing_",
    "failed_tool",
    "internal_error",
    "Traceback",
    "Exception:",
    "agent:int:",
    "agent:rem:",
)


@dataclass(frozen=True)
class AcceptanceScenario:
    name: str
    user_text: str
    expected_action_type: str
    expected_tool: str | None = None


REQUIRED_SCENARIOS = (
    AcceptanceScenario(
        name="messy_finglish_reminder_normalization",
        user_text="mishe farda yadam bendazi ke ba sasan beram bashgah",
        expected_action_type="create_reminder",
        expected_tool="create_reminder",
    ),
    AcceptanceScenario(
        name="reminder_follow_up_resume",
        user_text="11:30 sobh",
        expected_action_type="create_reminder",
        expected_tool="create_reminder",
    ),
    AcceptanceScenario(
        name="confirm_reminder",
        user_text="Confirm",
        expected_action_type="create_reminder",
        expected_tool="create_reminder",
    ),
    AcceptanceScenario(
        name="cancel_pending_reminder",
        user_text="Cancel",
        expected_action_type="create_reminder",
        expected_tool=None,
    ),
    AcceptanceScenario(
        name="mark_done_callback",
        user_text="Mark Done",
        expected_action_type="reminder_action",
        expected_tool="reminder_action",
    ),
    AcceptanceScenario(
        name="casual_finglish_conversation",
        user_text="salam salam chetori?",
        expected_action_type="conversational_response",
        expected_tool=None,
    ),
    AcceptanceScenario(
        name="reply_context",
        user_text="Inja chi gofti?",
        expected_action_type="conversational_response",
        expected_tool=None,
    ),
    AcceptanceScenario(
        name="memory_query_selection",
        user_text="What do we know about Steel Door?",
        expected_action_type="read_memory",
        expected_tool="read_memory",
    ),
    AcceptanceScenario(
        name="save_note_selection",
        user_text="Save this note for Steel Door: Sarah said they may have an analyst role next month.",
        expected_action_type="save_note",
        expected_tool="save_note",
    ),
)


def _get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _state(result: Any) -> dict[str, Any]:
    state = _get(result, "state", None)
    if state is not None:
        return state
    metadata = _get(result, "metadata", {})
    if isinstance(metadata, dict):
        return metadata
    return {}


def _response_text(result: Any) -> str:
    for key in ("final_response", "response_text", "message", "text"):
        value = _get(result, key, None)
        if isinstance(value, str) and value:
            return value
    return ""


def _tool_names(result: Any) -> set[str]:
    state = _state(result)
    raw_calls = state.get("tool_calls") or _get(result, "tool_calls", []) or []
    names: set[str] = set()
    for call in raw_calls:
        name = _get(call, "name", None) or _get(call, "tool_name", None) or _get(call, "workflow", None)
        if name:
            names.add(str(name))
    return names


def _created_reminders(result: Any) -> list[Any]:
    state = _state(result)
    reminders = state.get("created_reminders") or _get(result, "created_reminders", []) or []
    return list(reminders)


def _pending_workflow(result: Any) -> Any:
    state = _state(result)
    return state.get("pending_workflow") or _get(result, "pending_workflow", None)


def _workflow_id(workflow: Any) -> str | None:
    if workflow is None:
        return None
    return _get(workflow, "workflow_id", None) or _get(workflow, "thread_id", None) or _get(workflow, "id", None)


def _assert_no_internal_state_leaks(*results: Any) -> None:
    for result in results:
        text = _response_text(result)
        for term in LEAK_TERMS:
            assert term not in text


def _assert_natural_clarification(text: str) -> None:
    lowered = text.lower()
    assert "what time" in lowered
    assert "remind" in lowered
    assert "missing" not in lowered


@pytest.fixture
def donna_loop():
    """Future Phase B test harness.

    Phase B should provide app.graphs.donna_graph.create_donna_graph_test_harness
    with async handle_message/handle_callback methods. Until then, these
    behavioral acceptance tests are expected-failing by design.
    """

    try:
        from app.graphs.donna_graph import create_donna_graph_test_harness
    except ModuleNotFoundError:
        pytest.xfail("Phase B pending: DonnaGraph test harness is not implemented yet.")
    except ImportError:
        pytest.xfail("Phase B pending: DonnaGraph test harness export is not implemented yet.")

    return create_donna_graph_test_harness(now_local=FIXED_NOW_LOCAL)


def test_acceptance_contract_covers_required_phase_a_scenarios():
    names = {scenario.name for scenario in REQUIRED_SCENARIOS}

    assert "messy_finglish_reminder_normalization" in names
    assert "reminder_follow_up_resume" in names
    assert "confirm_reminder" in names
    assert "cancel_pending_reminder" in names
    assert "mark_done_callback" in names
    assert "casual_finglish_conversation" in names
    assert "reply_context" in names
    assert "memory_query_selection" in names
    assert "save_note_selection" in names


def test_internal_state_leak_terms_are_guarded():
    assert "Needs clarification" in LEAK_TERMS
    assert "missing_" in LEAK_TERMS
    assert "failed_tool" in LEAK_TERMS
    assert "internal_error" in LEAK_TERMS
    assert "Traceback" in LEAK_TERMS
    assert "agent:int:" in LEAK_TERMS
    assert "agent:rem:" in LEAK_TERMS


@pytest.mark.asyncio
async def test_messy_finglish_reminder_normalization(donna_loop):
    result = await donna_loop.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-1",
        text="mishe farda yadam bendazi ke ba sasan beram bashgah",
    )

    state = _state(result)
    text = _response_text(result)

    assert state["action_type"] == "create_reminder"
    assert state["normalized_task"] == NORMALIZED_GYM_TASK
    assert state["normalized_date_local"] == EXPECTED_TOMORROW
    assert "time" in state["missing_fields"]
    assert not _created_reminders(result)
    _assert_natural_clarification(text)
    _assert_no_internal_state_leaks(result)


@pytest.mark.asyncio
async def test_reminder_follow_up_time_resumes_same_pending_workflow(donna_loop):
    first = await donna_loop.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-1",
        text="mishe farda yadam bendazi ke ba sasan beram bashgah",
    )
    first_pending = _pending_workflow(first)

    second = await donna_loop.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-2",
        text="11:30 sobh",
    )

    state = _state(second)
    second_pending = _pending_workflow(second)
    text = _response_text(second)

    assert state["action_type"] == "create_reminder"
    assert state["normalized_task"] == NORMALIZED_GYM_TASK
    assert state["normalized_datetime_local"].startswith(f"{EXPECTED_TOMORROW}T11:30")
    assert _workflow_id(second_pending) == _workflow_id(first_pending)
    assert "time" not in state.get("missing_fields", [])
    assert "what time" not in text.lower()
    assert state.get("approval_required") or _created_reminders(second)
    assert "mishe farda" not in " ".join(
        str(_get(reminder, "task", "")) for reminder in _created_reminders(second)
    ).lower()
    _assert_no_internal_state_leaks(first, second)


@pytest.mark.asyncio
async def test_confirm_reminder_creates_normalized_reminder_and_completes_pending(donna_loop):
    await donna_loop.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-1",
        text="mishe farda yadam bendazi ke ba sasan beram bashgah",
    )
    pending = await donna_loop.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-2",
        text="11:30 sobh",
    )

    result = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cb-1",
        callback_action="confirm",
        callback_payload={"workflow_id": _workflow_id(_pending_workflow(pending))},
    )

    reminders = _created_reminders(result)
    state = _state(result)

    assert len(reminders) == 1
    assert _get(reminders[0], "task") == NORMALIZED_GYM_TASK
    assert _get(reminders[0], "reminder_at_local").startswith(f"{EXPECTED_TOMORROW}T11:30")
    assert _get(_pending_workflow(result), "status") == "completed"
    assert "reminder" in _response_text(result).lower()
    assert "set" in _response_text(result).lower() or "saved" in _response_text(result).lower()
    assert state.get("action_type") == "create_reminder"
    assert state.get("buttons")
    callback_values = [
        _get(button, "callback_data", "")
        for row in state.get("buttons", [])
        for button in row
    ]
    assert any(value.startswith("agent:rem:done:") for value in callback_values)
    assert any(value.startswith("agent:rem:cancel:") for value in callback_values)
    _assert_no_internal_state_leaks(result)


@pytest.mark.asyncio
async def test_cancel_pending_reminder_is_safe_and_idempotent(donna_loop):
    first = await donna_loop.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="msg-1",
        text="mishe farda yadam bendazi ke ba sasan beram bashgah",
    )
    workflow_id = _workflow_id(_pending_workflow(first))

    cancel_payload = {"workflow_id": workflow_id}
    result = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cb-cancel-1",
        callback_action="cancel",
        callback_payload=cancel_payload,
    )
    duplicate = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cb-cancel-1",
        callback_action="cancel",
        callback_payload=cancel_payload,
    )

    assert _response_text(result) == "Done — I won’t set that reminder."
    assert not _created_reminders(result)
    assert not _created_reminders(duplicate)
    assert _get(_pending_workflow(result), "status") == "cancelled"
    _assert_no_internal_state_leaks(result, duplicate)


@pytest.mark.asyncio
async def test_reminder_action_buttons_are_explicit_and_natural(donna_loop):
    done_reminder = await donna_loop.seed_reminder(
        user_id="user-1",
        chat_id="chat-1",
        task="Call Steel Door",
        reminder_at_local=f"{EXPECTED_TOMORROW}T10:00:00+01:00",
    )
    cancel_reminder = await donna_loop.seed_reminder(
        user_id="user-1",
        chat_id="chat-1",
        task="Cancel Steel Door follow-up",
        reminder_at_local=f"{EXPECTED_TOMORROW}T11:00:00+01:00",
    )
    edit_reminder = await donna_loop.seed_reminder(
        user_id="user-1",
        chat_id="chat-1",
        task="Edit Steel Door follow-up",
        reminder_at_local=f"{EXPECTED_TOMORROW}T12:00:00+01:00",
    )

    done = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cb-done",
        callback_action="mark_done",
        callback_payload={"reminder_id": _get(done_reminder, "id")},
    )
    cancel = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cb-cancel-reminder",
        callback_action="cancel_reminder",
        callback_payload={"reminder_id": _get(cancel_reminder, "id")},
    )
    edit = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cb-edit",
        callback_action="edit_time",
        callback_payload={"reminder_id": _get(edit_reminder, "id")},
    )

    assert _state(done)["action_type"] == "reminder_action"
    assert "reminder_action" in _tool_names(done)
    assert "reminder_action" in _tool_names(cancel)
    assert "reminder_action" in _tool_names(edit)
    assert _get(done, "reminder_status", None) == "done" or "completed" in _response_text(done).lower()
    assert "cancel" in _response_text(cancel).lower()
    assert "what" in _response_text(edit).lower()
    assert "time" in _response_text(edit).lower()
    _assert_no_internal_state_leaks(done, cancel, edit)


@pytest.mark.asyncio
async def test_reminder_action_idempotency_and_cross_state_safety(donna_loop):
    done_reminder = await donna_loop.seed_reminder(
        user_id="user-1",
        chat_id="chat-1",
        task="Done safety",
        reminder_at_local=f"{EXPECTED_TOMORROW}T10:00:00+01:00",
    )
    cancel_reminder = await donna_loop.seed_reminder(
        user_id="user-1",
        chat_id="chat-1",
        task="Cancel safety",
        reminder_at_local=f"{EXPECTED_TOMORROW}T11:00:00+01:00",
    )

    done_id = _get(done_reminder, "id")
    cancel_id = _get(cancel_reminder, "id")

    first_done = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="done-1",
        callback_action="mark_done",
        callback_payload={"reminder_id": done_id},
    )
    duplicate_done = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="done-1",
        callback_action="mark_done",
        callback_payload={"reminder_id": done_id},
    )
    cancel_after_done = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cancel-after-done",
        callback_action="cancel_reminder",
        callback_payload={"reminder_id": done_id},
    )

    first_cancel = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cancel-1",
        callback_action="cancel_reminder",
        callback_payload={"reminder_id": cancel_id},
    )
    duplicate_cancel = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="cancel-1",
        callback_action="cancel_reminder",
        callback_payload={"reminder_id": cancel_id},
    )
    mark_done_after_cancel = await donna_loop.handle_callback(
        user_id="user-1",
        chat_id="chat-1",
        message_id="done-after-cancel",
        callback_action="mark_done",
        callback_payload={"reminder_id": cancel_id},
    )

    assert _get(first_done, "reminder_status") == "done"
    assert _get(duplicate_done, "reminder_status") == "done"
    assert "already done" in _response_text(duplicate_done).lower()
    assert "won’t cancel" in _response_text(cancel_after_done).lower()

    assert _get(first_cancel, "reminder_status") == "cancelled"
    assert _get(duplicate_cancel, "reminder_status") == "cancelled"
    assert "already cancelled" in _response_text(duplicate_cancel).lower()
    assert "won’t mark it done" in _response_text(mark_done_after_cancel).lower()
    _assert_no_internal_state_leaks(
        first_done,
        duplicate_done,
        cancel_after_done,
        first_cancel,
        duplicate_cancel,
        mark_done_after_cancel,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("user_text", ["salam salam chetori?", "khoobi?", "esmet chie?"])
async def test_casual_finglish_and_persian_conversation_stays_conversational(donna_loop, user_text: str):
    result = await donna_loop.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id=f"casual-{user_text}",
        text=user_text,
    )

    state = _state(result)
    text = _response_text(result)

    assert state["action_type"] == "conversational_response"
    assert state["action_type"] != "unsupported"
    assert "it sounds like you're asking" not in text.lower()
    assert text.strip()
    assert state.get("normalized_language") in {"finglish", "fa"}
    _assert_no_internal_state_leaks(result)


@pytest.mark.asyncio
async def test_reply_context_answers_about_replied_to_message(donna_loop):
    result = await donna_loop.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="reply-1",
        text="Inja chi gofti?",
        reply_to_message_id="bot-msg-1",
        reply_text="I said Steel Door may have an analyst opening next month.",
        reply_from_bot=True,
    )

    text = _response_text(result)

    assert _state(result)["action_type"] == "conversational_response"
    assert "steel door" in text.lower()
    assert "analyst" in text.lower() or "opening" in text.lower()
    assert "clarify" not in text.lower()
    _assert_no_internal_state_leaks(result)


@pytest.mark.asyncio
async def test_memory_query_selects_read_memory_workflow(donna_loop):
    result = await donna_loop.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="memory-1",
        text="What do we know about Steel Door?",
    )

    state = _state(result)

    assert state["action_type"] == "read_memory"
    assert state.get("normalized_company") == "Steel Door"
    assert "read_memory" in _tool_names(result)
    assert state.get("requires_tool") is True
    _assert_no_internal_state_leaks(result)


@pytest.mark.asyncio
async def test_save_note_selects_controlled_save_note_workflow(donna_loop):
    result = await donna_loop.handle_message(
        user_id="user-1",
        chat_id="chat-1",
        message_id="save-1",
        text="Save this note for Steel Door: Sarah said they may have an analyst role next month.",
    )

    state = _state(result)

    assert state["action_type"] == "save_note"
    assert state.get("normalized_company") == "Steel Door"
    assert "save_note" in _tool_names(result)
    assert state.get("requires_tool") is True
    assert "sarah said they may have an analyst role next month" in state.get("normalized_note", "").lower()
    _assert_no_internal_state_leaks(result)


@pytest.mark.asyncio
async def test_unsupported_or_low_confidence_requests_do_not_call_tools(donna_loop):
    results: Iterable[Any] = [
        await donna_loop.handle_message(
            user_id="user-1",
            chat_id="chat-1",
            message_id="unsupported-1",
            text="hack_database now",
        ),
        await donna_loop.handle_message(
            user_id="user-1",
            chat_id="chat-1",
            message_id="unsupported-2",
            text="do the thing with that stuff",
        ),
    ]

    for result in results:
        state = _state(result)
        assert state["action_type"] in {"unsupported", "ask_clarification"}
        assert not _tool_names(result)
        assert not _created_reminders(result)
        _assert_no_internal_state_leaks(result)
