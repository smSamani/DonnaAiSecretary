# TASK 005 — Bounded Tool-Calling Agent Core (the architectural centerpiece)

## Objective

Replace DonnaGraph's one-shot "classify → single branch" router with a **bounded tool-calling agent**: one LLM that sees the conversation history + active case + memory snapshot, and calls allowlisted tools in a loop (hard-capped), pausing for human approval before any write, and composing a natural final reply. This is what makes "extract + save + remind in one turn", "read a case then update it", and "tools woven into conversation" actually work. Ship it behind a flag with a rollback to the current router path.

## Depends On

- TASK_002 (extraction), TASK_003 (update/close/delete tools), TASK_004 (case resolver). The agent binds all tools.

## Why This Must Happen

Per `docs/ARCHITECTURE_LOCK.md` v2 and `DECISIONS.md` D-18-001: the current core does exactly one action per message and the planner cannot call tools. That blocks features 1–3 and 9. This task implements the bounded loop the product needs, keeping every safety guarantee.

## Read First (mandatory)

- `REFERENCES.md` → "Tool-calling agent", "Human-in-the-loop / interrupts", "Persistence".
- `docs/ARCHITECTURE_LOCK.md` v2 (Bounded Agent Rules — obey all 6).
- `app/graphs/donna_graph.py` (current graph: `_build_message_graph`, tool executors `_execute_*`, `_generate_conversational_reply`, checkpointer usage, `_state_after_interrupt_if_needed` async pattern, thread-id `_` separator rule).
- `app/agent/jobhunter_agent.py` `_handle_with_donna_graph` (adapter; history load/record; buttons conversion).

## Allowed Files

```text
app/graphs/donna_agent.py            (new: the bounded tool-calling graph)  OR extend donna_graph.py behind a flag
app/graphs/agent_tools.py            (new: LangChain tool wrappers around the allowlisted tools)
app/agent/jobhunter_agent.py         (route to the new agent when the flag is on)
app/config.py                        (flags below)
app/graphs/donna_graph.py            (retain as fallback; do not delete)
tests/e2e/test_donna_agent_tool_calling.py  (new)
tests/agent/test_agent_flag_routing.py      (new)
docs/RUNTIME_CONFIGURATION.md, docs/PRODUCTION_RUNBOOK.md  (document flags + rollback)
```

## Forbidden Files / Actions

Do not:
- Remove or break the existing DonnaGraph router path — it is the rollback.
- Allow the LLM to call non-allowlisted tools or run arbitrary code.
- Let any create/update/close/delete/send run without approval (unless the user's message is itself the explicit confirmation of a just-proposed action).
- Let the loop run unbounded — enforce the iteration cap.
- Let the LLM write the DB directly — writes happen only in the tool node.
- Print secrets or leak internal state to the user.

## Requirements (step by step)

### 1. Tool wrappers (`app/graphs/agent_tools.py`)

Wrap each allowlisted capability as a LangChain tool (so `llm.bind_tools([...])` works), with a precise name, description, and Pydantic args schema. Tools (read-only vs write flagged):

- `read_memory(company: str)` — READ. Returns a case summary + recent events.
- `list_inventory(kind: str = "applications")` — READ.
- `resolve_case(message: str)` — READ. Returns the resolved job_id/candidates (wraps `CaseResolver`).
- `extract_application(text: str)` — READ. Returns structured `ApplicationExtraction` (wraps `ApplicationExtractor`).
- `save_application(...)` — WRITE (approval). Wraps `SaveApplicationNoteTool`.
- `update_case(job_id, event_type, summary, ...)` — WRITE (approval). Wraps `UpdateCaseTool`.
- `create_reminder(task, when_local, job_id?)` — WRITE (approval). Wraps `CreateReminderTool`.
- `reminder_action(reminder_id, action)` — WRITE (approval) for cancel/delete; done may be lighter.
- `close_case(job_id)` / `delete_case(job_id)` — WRITE (approval; delete is destructive).

Each write tool's wrapper must carry a `requires_approval = True` marker and enough info to render an approval card. The wrappers themselves DO NOT execute during the LLM's "thinking"; they are executed only by the tool node after approval (see step 3). A clean way: the LLM emits `tool_calls`; the graph decides per-tool whether approval is needed; only after approval does the tool node actually invoke the underlying tool with a request-scoped session + idempotency key.

### 2. Graph shape (`app/graphs/donna_agent.py`)

State (extend the existing `DonnaGraphState` idea): include `messages` (LangChain message list), `iteration` (int), `active_job_id`, `pending_tool_call` (the write awaiting approval), plus the existing identity/thread fields.

Nodes and edges:
```text
START -> context_retrieval -> agent
agent (LLM.bind_tools) -> route_after_agent:
    - if no tool_calls            -> final_response
    - if iteration >= MAX         -> final_response   (forced stop)
    - if next tool is READ-only   -> tool_execution
    - if next tool is a WRITE     -> approval_interrupt
approval_interrupt -> on approve -> tool_execution ; on reject -> agent (tell it the user declined)
tool_execution -> observation -> agent   (increment iteration; append tool result as a ToolMessage)
final_response -> response_guardrail -> persistence -> END
```

- `context_retrieval`: load conversation history (already available via the adapter's `conversation_history`), set `active_job_id` (via CaseResolver's active-case helper), build a compact memory snapshot, and seed the system prompt.
- `agent`: `llm.bind_tools(tools).ainvoke(messages)`. Append the AI message. Read `.tool_calls`.
- `route_after_agent`: implement the bounded logic above. Iteration cap = `config.donna_max_agent_iterations` (default 4).
- `approval_interrupt`: `interrupt(approval_payload)` — JSON-serializable, includes action type, human-readable summary, normalized args, and button spec (`build_interrupt_keyboard`-style, but generalized in TASK_008). Resume with `Command(resume={"decision": "approve|reject", ...})`. Side effects before the interrupt must be idempotent/none.
- `tool_execution`: invoke the underlying real tool (from TASK_002/003 + existing) with a request-scoped session + idempotency key; append a `ToolMessage` with the result; increment `iteration`.
- `observation`: fold the tool result so the next `agent` step can use it.
- `final_response`: compose Donna's natural reply from the messages/observations, in the user's language, no internal leakage; attach buttons if a proposal is pending.
- `response_guardrail` + `persistence`: reuse existing guardrail/persistence logic (sanitize; save timeline; save pending workflow/audit).

### 3. Approval boundary (critical)

- READ-only tools run immediately (no approval).
- WRITE tools always pause at `approval_interrupt` and render a scenario card+buttons (TASK_008 provides the generalized builder; until then reuse Confirm/Cancel).
- EXCEPTION: if the user's current message is itself an explicit confirmation of a just-proposed write (e.g. pressing Confirm, or replying "yes"), the resume path proceeds to execute. This is the same interrupt/resume mechanism already used for reminders — reuse `AsyncPostgresSaver` + stable `thread_id` (with `_` separator, never `:`), `Command(resume=...)`, and `await ...aget_state(...)` (never sync).
- Duplicate approvals must be idempotent (the underlying tools already dedupe by idempotency key).

### 4. Iteration cap + forced stop

- Track `iteration` in state; increment in `tool_execution`.
- In `route_after_agent`, if `iteration >= MAX`, go to `final_response` even if the LLM wants more tools. In `final_response`, if there is unfinished work, ask a safe clarification rather than looping.

### 5. System prompt (context engineering)

Write a strong Donna system prompt (persona + capabilities + the tool list + when to use each + safety: never invent tools, always propose writes for approval, prefer conversation for chit-chat, use conversation history, keep replies in the user's language/style). Model it on the improved `DonnaPlanner` prompt and the conversational prompt already in the repo.

### 6. Flag + adapter routing

- `config.use_donna_agent` (env `USE_DONNA_AGENT`, default `false`) — when true, `JobHunterAgent._handle_with_donna_graph` routes to the new agent graph; otherwise the current router path (Sprint 17.5) runs. `USE_DONNA_GRAPH` remains the outer switch; `USE_DONNA_AGENT` selects the agent implementation.
- Thread the process checkpointer, session_factory, planner (fallback), extractor, resolver, conversational LLM, and conversation_history into the new graph exactly as the current adapter threads them.

### 7. Fallback

- If the agent LLM is unavailable or errors, fall back to the existing DonnaGraph router path (or a safe conversational reply). Never crash the turn.

## Acceptance Criteria

- With `USE_DONNA_AGENT=false`, behavior is exactly the current Sprint 17.5 path (regression-safe).
- With `USE_DONNA_AGENT=true` (local e2e, deterministic/stubbed LLM emitting scripted tool_calls):
  - "Here is a JD: …" → agent calls `extract_application` then proposes `save_application` with an approval card; on approve, a structured Job is saved (one write, idempotent).
  - "I emailed Steel Door to follow up" → agent calls `resolve_case` → proposes `update_case` (follow_up_email) → on approve, one JobEvent + field update.
  - "remind me tomorrow at 10 to send my CV" → proposes `create_reminder` → on approve, one reminder.
  - "close the Steel Door case" → proposes `close_case` → on approve, status=closed.
  - Casual message → no tool calls, natural reply, uses history.
  - The loop never exceeds `MAX` iterations; forced stop yields a safe final reply.
  - No write executes without an approval resume.
  - No internal-state leak; secret scan passes.
- Native interrupt/resume works on Python 3.11 with `AsyncPostgresSaver` (mirror the Sprint 17 native-interrupt test).

## Tests Required

- `tests/e2e/test_donna_agent_tool_calling.py`: scripted-LLM e2e covering the scenarios above with a file-backed DB and a fake tool-calling LLM (return canned `tool_calls`, then a final message). Assert DB writes happen only after approval, idempotency on duplicate approve, iteration cap enforced, no leaks.
- `tests/agent/test_agent_flag_routing.py`: flag off → old path; flag on → new graph.
- Reuse/extend the native-interrupt py311 test to cover an agent write-approval resume.

## Rollback

Set `USE_DONNA_AGENT=false` (or `USE_DONNA_GRAPH=false`) and restart the service. The old router path is untouched and remains the safety net.

## Handoff Update Required

Update STATUS.md/HANDOFF.md with the graph node list, state shape, flag names, and the approval payload schema (so TASK_006/007/008 build on stable contracts).

## Prompt To Use

```text
Read control files, ARCHITECTURE_LOCK.md v2, GOAL.md, REFERENCES.md, DECISIONS.md, and this task.
Read the official tool-calling + interrupts + persistence docs for the INSTALLED versions and record
what you used. Implement ONLY TASK 005: a bounded (capped) tool-calling agent behind USE_DONNA_AGENT,
approval before every write, allowlisted tools only, LLM never writes the DB, old router path kept as
rollback. Deterministic scripted-LLM tests. Run tests + secret scan + debug checks. Update STATUS and HANDOFF.
```
