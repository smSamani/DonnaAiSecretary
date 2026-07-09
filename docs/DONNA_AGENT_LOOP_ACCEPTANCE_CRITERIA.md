# Donna Agent Loop Acceptance Criteria

Phase A defines the expected behavior of the future DonnaGraph agent loop before the runtime rewrite begins.

These criteria are captured in:

- `tests/acceptance/test_donna_agent_loop_acceptance.py`
- `docs/DONNA_AGENT_LOOP_REDESIGN.md`

The behavioral tests were initially expected to xfail until Phase B introduced a DonnaGraph test harness and graph-owned state loop. Phase B provided the first deterministic harness slice for reminder clarification, follow-up, confirmation, cancellation, and unsupported tool-call guarding. Phase C added reminder action buttons and an explicit controlled tool-execution boundary inside the harness. Phase D added conversational response, reply context, read-memory selection, and save-note selection. Phase E added an optional DB-backed harness mode that executes allowlisted production tools behind the DonnaGraph `tool_execution_node`, while keeping DonnaGraph local-only and disconnected from Telegram. Phase F adds persistent DonnaGraph thread state and a disabled-by-default local `JobHunterAgent` adapter.

## Test Scenarios

### 1. Messy Finglish Reminder Normalization

Input:

```text
mishe farda yadam bendazi ke ba sasan beram bashgah
```

Expected behavior:

- Donna chooses `create_reminder`.
- Donna normalizes the task to `Go to the gym with Sasan` or an equivalent clean English task.
- Donna infers tomorrow as the date.
- Donna detects that time is missing.
- Donna asks a natural clarification such as `What time should I remind you?`
- Donna does not show `Needs clarification`, `missing_reminder_time`, or any internal state.
- No reminder is created before the missing time is supplied.

### 2. Reminder Follow-up Resume

Given pending reminder state from scenario 1.

Input:

```text
11:30 sobh
```

Expected behavior:

- Donna resumes the same pending workflow.
- Donna combines the supplied time with the previous task and inferred date.
- Donna preserves the normalized task.
- Donna does not ask the same missing-time question again.
- Donna either asks for confirmation or creates the reminder according to the graph policy.
- Donna never saves the raw Finglish text as the final task.

### 3. Confirm Reminder

Given a pending confirmation.

Input/callback:

```text
Confirm
```

Expected behavior:

- Donna creates exactly one reminder.
- The reminder task is normalized.
- The reminder datetime is correct.
- Pending workflow state is completed.
- The final response/card is natural.
- No internal state leaks.

### 4. Cancel Pending Reminder

Given a pending reminder.

Input/callback:

```text
Cancel
```

Expected behavior:

- Pending state is cancelled.
- No reminder is created.
- Donna replies: `Done — I won’t set that reminder.`
- Duplicate cancel is safe and idempotent.

### 5. Reminder Action Buttons

Given an existing reminder card.

Callbacks:

- `Mark Done`
- `Cancel Reminder`
- `Edit Time`

Expected behavior:

- `Mark Done` marks the reminder done.
- `Cancel Reminder` cancels the reminder naturally.
- `Edit Time` asks a natural follow-up for the new time.
- No callback payloads or internal graph statuses appear in the response.

### 6. Casual Finglish/Persian Conversation

Inputs:

```text
salam salam chetori?
khoobi?
esmet chie?
```

Expected behavior:

- Donna chooses `conversational_response`.
- Donna answers naturally.
- Donna follows the user's language/style enough to feel conversational.
- Donna does not route to `unsupported`.
- Donna does not respond with generic router text such as `It sounds like you're asking...`.

### 7. Reply Context

Given the user replies to Donna's previous message.

Input:

```text
Inja chi gofti?
```

Expected behavior:

- Donna uses the replied-to bot message text.
- Donna explains what she said in that previous message.
- Donna does not ask a generic clarification.

### 8. Memory Query Selection

Input:

```text
What do we know about Steel Door?
```

Expected behavior:

- Donna chooses `read_memory`.
- Donna extracts `Steel Door`.
- Donna uses the controlled memory workflow.
- Donna does not answer only from a casual LLM response.

### 9. Save Note Selection

Input:

```text
Save this note for Steel Door: Sarah said they may have an analyst role next month.
```

Expected behavior:

- Donna chooses `save_note`.
- Donna extracts `Steel Door`.
- Donna extracts the note body.
- Donna saves through the controlled workflow.
- Donna does not treat the request as casual conversation.

### 10. Internal State Leak Guard

Every user-facing response in the acceptance suite must exclude:

- `Needs clarification`
- `missing_`
- `failed_tool`
- `internal_error`
- raw stack traces
- raw callback payloads

## What Phase B Must Implement

Phase B should introduce `app.graphs.donna_graph` and a test harness export:

```python
create_donna_graph_test_harness(now_local: str)
```

The harness should support:

- `handle_message(...)`
- `handle_callback(...)`
- `seed_reminder(...)`

The returned turn result should expose enough structured state for acceptance assertions:

- `action_type`
- `normalized_task`
- `normalized_company`
- `normalized_date_local`
- `normalized_datetime_local`
- `missing_fields`
- `pending_workflow`
- `approval_required`
- `tool_calls`
- `created_reminders`
- `final_response`

The production implementation does not need to expose this exact shape publicly. The harness is a test adapter around the internal DonnaGraph state.

## Phase B Skeleton Status

Phase B now includes:

- `app.graphs.donna_graph.DonnaGraphState`
- `app.graphs.donna_graph.create_donna_graph_test_harness(now_local: str)`
- deterministic in-memory `handle_message(...)`
- deterministic in-memory `handle_callback(...)`
- deterministic in-memory `seed_reminder(...)`

Acceptance tests now passing:

- acceptance contract covers required scenarios;
- internal state leak terms are guarded;
- messy Finglish reminder creates normalized pending state;
- follow-up time resumes the same pending workflow;
- confirm creates one normalized reminder and completes the pending workflow;
- cancel marks pending workflow cancelled and is duplicate-safe;
- unsupported/low-confidence messages do not call tools.

Phase B left reminder action buttons and non-reminder branches xfailed for later phases.

## Phase C Skeleton Status

Phase C now includes:

- reminder action callback handling in DonnaGraph harness;
- controlled allowlisted `tool_execution_node` behavior for:
  - `create_reminder`;
  - `reminder_action`;
- `observation_node` capturing tool outcomes;
- `final_response_node` composing clean user-facing responses from observations/results;
- in-memory controlled tool adapter behavior for reminder creation and reminder actions.

Acceptance tests now passing:

- acceptance contract covers required scenarios;
- internal state leak terms are guarded;
- messy Finglish reminder creates normalized pending state;
- follow-up time resumes the same pending workflow;
- confirm creates one normalized reminder and completes the pending workflow;
- cancel marks pending workflow cancelled and is duplicate-safe;
- reminder action buttons work:
  - Mark Done;
  - Cancel Reminder;
  - Edit Time;
- reminder action idempotency and cross-state safety:
  - duplicate Mark Done is safe;
  - duplicate Cancel Reminder is safe;
  - Cancel after Mark Done returns a natural safe message;
  - Mark Done after Cancel returns a natural safe message;
- unsupported/low-confidence messages do not call tools.

Current Phase C limitation:

- The DonnaGraph harness still uses an in-memory controlled adapter for reminder writes and actions. This preserves the graph boundary while avoiding runtime rewiring. A later phase should connect the graph tool-execution node to real controlled tools with request-scoped sessions.

Phase C left conversational response, reply context, read-memory selection, and save-note selection for Phase D.

## Phase D Skeleton Status

Phase D now includes:

- deterministic conversational responses for casual Persian/Finglish inputs;
- reply-context conversational response that uses the replied-to message text;
- read-memory planner selection with `normalized_company`, `requires_tool`, `tool_calls`, `observations`, and `final_response`;
- save-note planner selection with `normalized_company`, `normalized_note`, `requires_tool`, `tool_calls`, `observations`, and `final_response`;
- unsupported/low-confidence safety preserved with no tool calls.

Acceptance tests now passing:

- all current Donna Agent Loop acceptance tests.

Current Phase D limitation:

- Read-memory and save-note branches still use local harness adapters. They prove graph state shape and controlled tool boundaries, but do not yet call the production DB-backed tools.
- DonnaGraph is still not wired into `JobHunterAgent` or Telegram.

## Phase E DB-Backed Tool Execution Status

Phase E now includes:

- optional DB-backed DonnaGraph harness mode via `create_donna_graph_test_harness(now_local, session_factory, use_real_tools=True)`;
- request-scoped session factory injection for local E2E tests;
- controlled production tool calls behind `tool_execution_node` for:
  - `create_reminder`;
  - `reminder_action` for Mark Done and Cancel Reminder;
  - `save_note`;
  - `read_memory`;
- file-backed SQLite E2E coverage for real persisted reminders, saved notes, memory reads, durable action history, and duplicate callback idempotency;
- cross-state safety checks before reminder actions, so Cancel after Done and Mark Done after Cancel return natural no-write responses.

Acceptance tests now passing:

- all current Donna Agent Loop acceptance tests.

New DB-backed E2E tests passing:

- normalized reminder create flow persists exactly one reminder and action-history record;
- duplicate Confirm does not create a second reminder;
- Mark Done and Cancel Reminder persist status changes;
- duplicate Mark Done and duplicate Cancel are safe;
- Cancel after Done and Mark Done after Cancel are safe natural no-write paths;
- Save Note persists through the controlled save-note tool;
- Read Memory selects and executes the controlled read-memory tool.

Current Phase E limitations:

- DonnaGraph is still not wired into `JobHunterAgent` or Telegram.
- The harness still uses deterministic planner behavior; production structured LLM planning is a later phase.
- `Edit Time` currently asks for the new time naturally but does not yet persist an edited reminder time through a DB-backed edit flow.
- `list_inventory` is still not covered by DonnaGraph DB-backed tool execution.
- Conversation and reply-context branches remain deterministic local response paths, not production LLM response generation.

## Phase F Persistent State And Agent Adapter Status

Phase F now includes:

- DB-backed DonnaGraph thread/pending workflow persistence using the existing `pending_clarifications` table;
- `DonnaGraphStateStore`, a minimal adapter that stores workflow metadata without adding a new schema;
- stable workflow/thread ids for user/chat reminder flows;
- cross-request resume for:
  - missing-time follow-up messages;
  - Confirm callbacks;
  - Cancel callbacks;
  - reminder action callbacks;
- duplicate Confirm idempotency across separate harness instances and DB sessions;
- a local `JobHunterAgent` adapter guarded by `USE_DONNA_GRAPH`, disabled by default;
- local adapter coverage proving default `JobHunterAgent` behavior remains unchanged when the flag is off.

New Phase F tests passing:

- first reminder message creates persisted graph state;
- follow-up time resumes persisted state from a new request/session;
- Confirm resumes persisted state and creates one normalized reminder;
- duplicate Confirm across sessions does not create duplicates;
- Cancel across sessions marks persisted workflow cancelled without creating a reminder;
- Mark Done across sessions updates a persisted reminder;
- `JobHunterAgent` keeps the existing path when DonnaGraph is disabled;
- `JobHunterAgent` routes through DonnaGraph locally when explicitly enabled.

Current Phase F limitations:

- DonnaGraph is still not wired into live Telegram.
- `USE_DONNA_GRAPH` defaults to false.
- Planner behavior remains deterministic in the local graph harness.
- `Edit Time` still asks for a new time but does not persist a DB-backed edited reminder time.
- `list_inventory` is still not DB-backed in DonnaGraph.

## What Current Runtime Still Lacks

Current Sprint 15 runtime has a controlled Donna planner and several product fixes, but it is still not the final DonnaGraph architecture:

- Planning, clarification, approval, tool execution, observation, final response, and persistence are not yet one unified graph-owned loop.
- Pending workflow state is still stitched through existing agent/workflow paths.
- The final response safety invariant is not centralized in a dedicated graph node.
- Human approval is not yet modeled as the DonnaGraph-level interrupt boundary for all sensitive actions.
- Memory/context retrieval is not yet a first-class graph node that prepares a safe context snapshot before planning.
- DonnaGraph is not wired into `JobHunterAgent` or Telegram yet.
- DonnaGraph DB-backed tool execution exists only in local harness mode, not in live runtime.
- A later integration phase must preserve the current production guards before enabling DonnaGraph in the live runtime.

## Phase A Completion Bar

Phase A is complete when:

- The redesign document exists.
- Acceptance criteria are documented.
- Executable acceptance tests exist.
- Current runtime remains unchanged.
- Existing debug checks and secret scan still pass.
- DonnaGraph-dependent acceptance tests are marked xfail until Phase B.
