import logging

import pytest

from app.graphs.workflow_runner import WorkflowRunner


class FailingCheckpointLikeGraph:
    async def ainvoke(self, state, config):
        raise RuntimeError(
            "checkpoint write failed for postgresql://admin-user:password-value@example.invalid/db "
            "Traceback (most recent call last): backend internals"
        )


@pytest.mark.asyncio
async def test_checkpoint_failure_returns_safe_error_without_raw_backend_details(caplog):
    runner = WorkflowRunner(FailingCheckpointLikeGraph())

    with caplog.at_level(logging.ERROR):
        status, thread_id, final_state = await runner.start({"user_id": "u1", "text": "save note"})

    assert status == "failed"
    assert thread_id
    assert final_state["errors"] == ["I could not complete that safely. Please try again or rephrase the request."]
    assert "password" not in final_state["errors"][0]
    assert "postgresql://" not in caplog.text
    assert "Traceback" not in caplog.text


@pytest.mark.asyncio
async def test_checkpoint_resume_failure_returns_safe_retry_message(caplog):
    runner = WorkflowRunner(FailingCheckpointLikeGraph())

    with caplog.at_level(logging.ERROR):
        status, thread_id, final_state = await runner.resume("thread-1", "resume value", user_id="u1")

    assert status == "failed"
    assert thread_id == "thread-1"
    assert final_state["errors"] == ["I could not complete that safely. Please try again or rephrase the request."]
    assert "password" not in final_state["errors"][0]
    assert "checkpoint write failed" not in caplog.text
    assert "Traceback" not in caplog.text
