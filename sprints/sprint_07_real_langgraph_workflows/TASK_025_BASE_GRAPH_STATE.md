# TASK 025 — Base Graph State

## Objective

Create the shared serializable graph state contract used by V3 LangGraph workflows.

## Depends On

- AgentRequest and AgentResult exist.
- Sprint 06 tools are implemented or interface-ready.

## Allowed Files

```text
app/graphs/base.py
tests/graphs/test_base_state.py
```

## Forbidden Files / Actions

Do not:

- implement specific workflow graphs;
- store DB sessions in graph state;
- store Telegram Bot/Message objects;
- store secrets;
- store huge transcripts;
- add V1 fallback.

## Required State Fields

Create a compact serializable state with fields equivalent to:

```text
request_id
user_id
chat_id
message_id
text
input_type
timezone
reply_to_message_id
reply_summary
intent
memory_snapshot
resolved_context
tool_input
tool_result
card_payload
buttons
needs_user_input
interrupt_type
interrupt_payload
resume_value
idempotency_key
action_history_id
timeline_ids
errors
warnings
```

## Rules

- State must be JSON-serializable or checkpoint-safe.
- Store IDs and summaries, not complex runtime objects.
- Business data belongs in PostgreSQL, not checkpoint state.
- Checkpoints are workflow state only.

## Acceptance Criteria

- base state type/model exists;
- serialization test passes;
- no DB/Telegram runtime objects allowed;
- compile passes.

## Required Checks

```bash
python -m compileall app
pytest tests/graphs/test_base_state.py
```

## Handoff Update Required

Set next task to:

```text
TASK_026_WORKFLOW_RUNNER.md
```
