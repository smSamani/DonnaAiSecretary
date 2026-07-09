# Donna Agent Loop Redesign

## Current Problem

Ai Secretary V3 has strong production infrastructure: request-scoped database sessions, durable action history, LangGraph workflow runners, Telegram transport guards, callback handling, checkpointing, and focused tools. The weakness is the core agent loop.

Today Donna behaves like a routed workflow bot:

- Telegram handlers build an `AgentRequest`, then `JobHunterAgent` routes to one of several isolated handlers.
- The router/planner decides a top-level intent, but there is no single durable state machine that owns the full conversation turn.
- Each workflow handles its own slice of state, so cross-turn context such as "the user supplied the missing time for the pending reminder" is stitched together manually.
- Clarification, approval, tool execution, observation, and final response are not first-class graph nodes.
- Internal workflow statuses can leak into user-facing responses because presentation is handled after-the-fact instead of as a final response node with safety invariants.
- Reminder creation can still depend on raw text unless every path remembers to pass normalized task data.
- Casual Persian/Finglish can fall through brittle routing because "conversation" is not modeled as a valid graph outcome beside tool use, clarification, and approval.

The product result is mechanical: Donna has tools, but she does not feel like one intelligent secretary thinking through the request, collecting missing details, asking for approval, executing allowed actions, observing results, and replying naturally.

## Official Docs Findings

Official LangChain and LangGraph docs point toward a stateful graph-centered design.

- LangChain defines an agent as a model plus a harness: the harness contains the prompt, tools, and middleware around the model loop. LangChain agents are built on LangGraph to gain durable execution, persistence, human-in-the-loop support, and debugging. Source: [LangChain overview](https://docs.langchain.com/oss/python/langchain/overview).
- LangGraph is the lower-level orchestration runtime for long-running, stateful agents. It is meant for agent orchestration where durable execution, human-in-the-loop, persistence, and memory matter. Source: [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview).
- "Thinking in LangGraph" recommends starting from the process, breaking it into discrete nodes, defining the decisions/transitions, and connecting those nodes with shared state. It distinguishes LLM steps, data steps, action steps, and user input steps. Source: [Thinking in LangGraph](https://docs.langchain.com/oss/python/langgraph/thinking-in-langgraph).
- LangGraph's Graph API models workflows with three primitives: State, Nodes, and Edges. Nodes do work, edges decide the next node, and state is the shared snapshot each node reads and updates. Source: [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api).
- State should contain data that must persist across steps, while derived prompt text should be formatted on-demand inside nodes. This is directly relevant to normalized task data, pending approval, observations, and final response. Source: [Thinking in LangGraph](https://docs.langchain.com/oss/python/langgraph/thinking-in-langgraph).
- LangGraph persistence separates checkpointers from stores. Checkpointers persist graph state for one thread and are appropriate for conversation continuity, interrupts, resumes, and fault tolerance. Stores are for cross-thread long-term data such as preferences, facts, and shared knowledge. Source: [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence).
- LangGraph interrupts pause execution at a point in a node, save state, and resume later with the same thread id. Interrupt payloads must be JSON-serializable, and side effects before an interrupt must be idempotent because the interrupted node can restart from the beginning. Source: [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts).
- LangChain human-in-the-loop guidance frames approval as a policy-controlled interrupt before sensitive tool calls. Humans can approve, edit, reject, or respond, and checkpointing is required so the agent can resume safely. Source: [LangChain human-in-the-loop](https://docs.langchain.com/oss/python/langchain/human-in-the-loop).
- LangChain short-term memory is thread-level state persisted by a checkpointer. It lets agents remember previous interactions in one conversation while keeping threads separate. Long conversations need trimming/summarization rather than dumping all history into every prompt. Source: [LangChain short-term memory](https://docs.langchain.com/oss/python/langchain/short-term-memory).
- Context engineering is the core reliability work: pass the right information and tools in the right format. The docs identify model context, tool context, and lifecycle context, and distinguish transient model context from persistent state/store context. Source: [Context engineering in agents](https://docs.langchain.com/oss/python/langchain/context-engineering).

Implication for Donna: V3 should not rely on a brittle intent router plus isolated workflow calls. Donna needs a single graph-owned agent loop where planning, context retrieval, clarification, approval, controlled tool execution, observation, final response, and persistence are explicit nodes with typed state.

## Target Architecture

Target loop:

```text
Telegram message
-> Load durable conversation/thread state
-> Load safe memory/context snapshot
-> Planner node
-> Decide:
   - answer conversationally
   - use tool
   - ask clarification
   - request human approval
   - resume pending workflow
-> Tool/Workflow node
-> Observation/result node
-> Reflection/final response node
-> Save durable state
-> Present Telegram response/card/buttons
```

Important shape:

- `JobHunterAgent` becomes a thin adapter into `DonnaGraph`, not the owner of routing and partial workflows.
- Telegram transport remains transport-only. It constructs input, passes it to the agent graph, and renders the graph output.
- Existing tools remain controlled and allowlisted.
- Existing domain graphs/tools can be wrapped as subgraph/tool-execution nodes during migration.
- Donna's reasoning is allowed only through structured planner/final-response outputs and graph state updates.
- Tool execution remains deterministic and auditable.

## State Schema

Recommended `DonnaGraphState` as a `TypedDict` or Pydantic model. Use raw data in state, not formatted prompts.

```python
class DonnaGraphState(TypedDict, total=False):
    # Transport/input identity
    user_id: str
    chat_id: str
    message_id: str
    thread_id: str
    user_text: str
    input_type: Literal["message", "callback"]
    locale_hint: str | None
    timezone: str

    # Telegram/reply context
    reply_context: dict
    callback: dict

    # Context and memory
    active_context: dict
    memory_snapshot: dict
    short_term_messages: list[dict]
    semantic_hits: list[dict]

    # Pending/resume state
    pending_workflow: dict | None
    resume_value: dict | str | None

    # Planning
    plan: dict | None
    action_type: str | None
    confidence: float
    normalized_language: str | None
    normalized_task: str | None
    normalized_company: str | None
    normalized_person: str | None
    normalized_datetime_local: str | None

    # Clarification/approval
    missing_fields: list[str]
    clarification_question: str | None
    approval_required: bool
    approval_request: dict | None
    approval_response: dict | None

    # Tool execution
    tool_calls: list[dict]
    tool_policy: dict
    observations: list[dict]
    tool_result: dict | None

    # Presentation
    final_response: str | None
    card: dict | None
    buttons: list[list[dict]]
    delivery_mode: str

    # Safety/audit
    idempotency_key: str
    audit: dict
    errors: list[str]
    internal_status: str | None
```

Design rules:

- `user_text` keeps the raw original input.
- `normalized_task` and related normalized fields are planner outputs, not replacements for raw input.
- `pending_workflow` is the durable cursor for clarification/approval flows.
- `tool_calls` are proposed controlled actions, not arbitrary tool names.
- `observations` store raw tool results so the final response node can compose a natural answer.
- `final_response` is the only user-facing text path. It must sanitize internal codes.

## Nodes

### `input_normalization_node`

Responsibilities:

- Normalize callback/message input into a common state shape.
- Parse callback domain/action/target ids into structured callback state.
- Derive idempotency key candidates.
- Do not decide final action.
- Do not write the database except safe raw-input/timeline logging if that is explicitly designed as idempotent.

### `context_retrieval_node`

Responsibilities:

- Load active company/application context.
- Load reply context.
- Load pending workflow by user/chat/thread.
- Load short-term thread memory from checkpointer or conversation timeline.
- Load safe memory snippets only when useful for planning.
- Produce compact `memory_snapshot` and `active_context`.

### `planner_node`

Responsibilities:

- Structured LLM or deterministic fallback.
- Output a typed plan only.
- Decide `action_type`, confidence, normalized task/company/person/datetime, missing fields, whether tool execution is required, and whether approval/confirmation is needed.
- Select only allowlisted tool/workflow names.
- It must not execute tools.
- It must not write the database.

Allowed planner action types:

- `conversational_response`
- `save_note`
- `read_memory`
- `create_reminder`
- `reminder_action`
- `list_inventory`
- `ask_clarification`
- `request_approval`
- `unsupported`

### `clarification_node`

Responsibilities:

- Convert missing fields into a natural user-facing question.
- Store pending workflow state.
- Interrupt or return a response depending on implementation phase.
- Never expose internal names like `missing_reminder_time`.

### `approval_node`

Responsibilities:

- Use LangGraph interrupt/checkpoint semantics for write/sensitive actions.
- Build JSON-serializable approval payloads for Telegram buttons.
- Examples: confirm reminder, cancel reminder, mark done, edit time, future destructive writes.
- Resume using the same graph thread id.
- Ensure side effects before interrupt are idempotent.

### `tool_execution_node`

Responsibilities:

- Execute only allowlisted controlled tool calls.
- Map structured tool calls to existing tools/subgraphs.
- Enforce idempotency keys.
- Use request-scoped database sessions.
- Return raw observations, not final prose.

### `observation_node`

Responsibilities:

- Interpret tool results into normalized observations.
- Decide whether tool result is sufficient, needs clarification, or needs a safe failure response.
- Append observations for final response generation.

### `final_response_node`

Responsibilities:

- Generate or compose Donna's natural final response.
- Build card/button payloads.
- Apply sanitization and internal-code filtering.
- Guarantee no raw `Needs clarification`, `missing_`, `failed_tool`, or internal errors leak.

### `persistence_node`

Responsibilities:

- Save conversation timeline.
- Save pending workflow status.
- Save audit/idempotency metadata.
- Update active context when appropriate.
- Keep long-term memory writes inside controlled tools, not conversational LLM output.

## Transitions

Core conditional transitions:

```text
START
-> input_normalization_node
-> context_retrieval_node
-> planner_node

planner_node:
  if action_type == conversational_response -> final_response_node
  if action_type == unsupported -> final_response_node
  if missing_fields -> clarification_node
  if approval_required -> approval_node
  if requires_tool -> tool_execution_node

clarification_node:
  -> persistence_node
  -> END with user-facing question and optional buttons

approval_node:
  -> interrupt/checkpoint
  on resume approve -> tool_execution_node
  on resume reject/cancel -> final_response_node
  on resume edit -> planner_node or tool_execution_node depending on edit shape

tool_execution_node:
  -> observation_node

observation_node:
  if insufficient result -> clarification_node
  if another controlled step needed -> planner_node
  if complete -> final_response_node

final_response_node:
  -> persistence_node
  -> END
```

No unbounded ReAct loop:

- Set an explicit `max_planner_iterations`, likely `2`.
- Tool selection remains from an allowlist.
- Any repeated insufficiency routes to clarification or safe failure, not another open-ended loop.

## Tool Boundary

Tools remain allowlisted:

- `save_note`
- `read_memory`
- `create_reminder`
- `reminder_action`
- `list_inventory`
- `conversational_response` as response generation only, not a write tool

Hard boundaries:

- No dynamic tool invention.
- No unbounded ReAct.
- No V1 fallback.
- No direct DB writes from Telegram handlers.
- Conversational LLM cannot write DB.
- Planner cannot execute tools.
- Tool execution node is the only place where controlled write tools run.
- All write tools require idempotency keys and request-scoped sessions.

## Human-in-the-loop

Use LangGraph interrupt/checkpoint semantics for confirmation and sensitive writes.

Initial HITL cases:

- Confirm reminder creation.
- Cancel reminder creation.
- Mark reminder done.
- Cancel existing reminder.
- Edit reminder time.
- Future sensitive writes such as deleting notes, changing application status, or sending external messages.

Telegram mapping:

- Interrupt payload contains a stable `approval_id`, action type, normalized arguments, summary, and button options.
- Telegram buttons contain callback data referencing the approval/thread id.
- Callback resumes the same graph thread with a JSON decision:

```json
{
  "decision": "approve",
  "approval_id": "...",
  "edited_args": null
}
```

Cancel/reject resumes with:

```json
{
  "decision": "reject",
  "reason": "user_cancelled"
}
```

Rules:

- The graph thread id is the durable cursor.
- Interrupt payloads are JSON-serializable.
- Side effects before interrupt must be idempotent or avoided.
- Approval/cancel duplicate callbacks must be safe.

## Memory Strategy

### Short-term Thread Memory

Use LangGraph checkpointer state for the active conversation thread:

- recent user/assistant messages;
- current pending workflow;
- planner decisions;
- tool observations;
- approval state.

Keep this bounded. Use trimming or summarization as conversations grow.

### Active Context

Maintain application-level active context:

- active company/application;
- active reminder if the user is replying to a reminder card;
- reply-to message metadata.

This context should be loaded by `context_retrieval_node` and available to planner/tool nodes.

### Semantic Memory

Use semantic search over saved notes only when relevant:

- read-memory query;
- ambiguous company/person resolution;
- planner uncertainty where memory can help.

Do not dump all memory into every prompt.

### Pending Workflow State

Pending workflow state belongs in graph state/checkpoints plus a DB index for lookup by user/chat/callback.

Stored fields:

- workflow type;
- graph thread id;
- normalized task/company/person/datetime;
- missing fields;
- approval payload;
- original text;
- status.

### Action History and Idempotency

Use durable action history for all writes:

- create reminder;
- mark done;
- cancel reminder;
- save note;
- future status changes.

Idempotency keys should include user, chat, message/callback id, action type, and target id when relevant.

## Migration Plan

### Phase A: Document + Expected Agent Loop Tests

No runtime rewrite yet.

- Add tests that express the target loop behavior in terms of public agent outcomes.
- Add golden tests for planner state, clarification, approval, and final responses.
- Add "no internal states" tests across user-facing responses.
- Keep current system running.

Deliverable:

- `docs/DONNA_AGENT_LOOP_REDESIGN.md`
- tests proving desired behavior, even if skipped or marked expected-fail initially where architecture is not ready.

### Phase B: Implement DonnaGraph Skeleton

- Create `app/graphs/donna_graph.py`.
- Define `DonnaGraphState`.
- Implement skeleton nodes with deterministic behavior.
- Wire graph with checkpointer.
- Keep existing `JobHunterAgent` public API and route into `DonnaGraph`.
- No tool migration yet except no-op/conversational path and controlled unsupported path.

Deliverable:

- A graph that handles casual conversation, unsupported requests, and structured planning without writes.

### Phase C: Migrate Reminder Flow Into DonnaGraph

- Move reminder planning, missing-time clarification, approval interrupt, create reminder execution, and final card response into DonnaGraph.
- Use LangGraph interrupts for Confirm/Cancel.
- Keep `CreateReminderTool` as the controlled DB writer.
- Ensure normalized task is saved.
- Ensure duplicate callbacks are safe.

Deliverable:

- Messy Finglish reminder flow works end-to-end through DonnaGraph.

### Phase D: Migrate Save/Read/List Flows

- Wrap `save_note`, `read_memory`, and `list_inventory` as controlled tool execution branches.
- Planner decides when memory is needed.
- Read-only memory queries remain read-only.
- Save note writes remain idempotent and approval-aware if risk grows.

Deliverable:

- All current capabilities run through one DonnaGraph loop.

### Phase E: DB-Backed Controlled Tool Execution

- Keep DonnaGraph local-only and disconnected from Telegram.
- Replace local harness adapters with DB-backed controlled tools behind `tool_execution_node`.
- Inject a request-scoped session factory into the graph harness.
- Prove reminder creation, reminder actions, save note, and read memory through real production tools.
- Add file-backed database E2E tests for persistence and idempotency.

Deliverable:

- DonnaGraph can execute allowlisted production tools in local test mode without planner-side writes or Telegram integration.

### Phase F: Persistent State And Local Agent Adapter

- Keep DonnaGraph disconnected from Telegram/live runtime.
- Persist DonnaGraph pending workflow state across requests/sessions.
- Reuse existing repository/session patterns and avoid a new schema unless needed.
- Add a disabled-by-default `JobHunterAgent` adapter behind `USE_DONNA_GRAPH`.
- Prove the existing `JobHunterAgent` path is unchanged when the flag is off.
- Prove the local adapter can handle reminder, conversation, save-note, read-memory, and unsupported paths when explicitly enabled.

Deliverable:

- Local DonnaGraph resume works through persistent thread state, and the agent adapter is available but off by default.

### Phase G: Live Runtime Integration Candidate

- Keep Telegram handlers transport-only.
- Add a controlled adapter from `JobHunterAgent` to DonnaGraph behind explicit local tests and rollout guards.
- Preserve current production timeout, authorization, one-poller, secret-sanitization, and shutdown protections.
- Keep the existing live runtime available until DonnaGraph integration passes equivalent regression coverage.
- Add remaining low-risk DonnaGraph DB-backed coverage before rollout, especially `list_inventory` and reminder Edit Time persistence.

Deliverable:

- Local runtime integration proof with no deployment yet.

### Phase H: Live Telegram Validation

- Keep Telegram handlers transport-only.
- Run local deterministic tests.
- Run server debug checks.
- Deploy safely with explicit excludes/scoped copy.
- Manual Telegram tests with allowed user.
- Validate one poller, no secret leakage, and no internal response leakage.

## Acceptance Tests

Donna is not "done" until these pass:

- Messy Finglish reminder becomes normalized task:
  - input: `mishe farda yadam bendazi ke ba sasan beram bashgah`
  - normalized task: `Go to the gym with Sasan`
- Missing time triggers natural clarification:
  - response: `Sure - what time should I remind you?`
- Follow-up time resumes same workflow:
  - input: `11:30 sobh`
  - state keeps original normalized task and date.
- Confirm creates reminder with normalized task.
- Duplicate Confirm does not create duplicate reminder.
- Cancel pending reminder marks pending state cancelled and creates no reminder.
- Mark Done button works.
- Cancel Reminder button works.
- Edit Time asks a natural follow-up.
- Reply context works:
  - replying `done` to a reminder card marks that reminder done.
  - replying with a reminder request to a company note uses reply company over active context.
- Casual Persian/Finglish does not become unsupported:
  - `Salam`
  - `Khoobi?`
- Memory query chooses `read_memory`.
- Save note request chooses `save_note`.
- List request chooses `list_inventory`.
- Unsupported risky request returns safe unsupported response.
- No raw internal states ever appear:
  - no `Needs clarification`;
  - no `missing_reminder_time`;
  - no `missing_company`;
  - no `missing_task`;
  - no `missing_`;
  - no `failed_tool`;
  - no `internal_error`.

## Recommended First Implementation Phase

Start with Phase A.

Do not immediately rip out the current agent. Instead:

1. Add tests that describe the DonnaGraph loop from the user's perspective.
2. Add tests for state transitions and interrupt/approval payloads.
3. Keep tests deterministic and local.
4. Mark only the truly future-architecture tests as expected-fail if needed.
5. Use those tests to guide Phase B skeleton implementation.

This prevents another round of symptom patches and gives the project a controlled migration path from routed workflow bot to a stateful, graph-owned AI secretary loop.
