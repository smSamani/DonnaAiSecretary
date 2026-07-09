# Codex Prompt — Sprint 18, TASK 005 (Bounded Tool-Calling Agent Core)

> Paste everything below the line into Codex. It is self-contained and ground-truth
> (verified against the repo on 2026-07-09). TASK 001–004 are DONE and merged; you build ONLY
> the agent core. The reviewer will check your work against the acceptance list, so follow the
> **Live-Only Traps** section exactly — those bugs pass every test but break the real bot.

---

You are implementing **TASK 005** of Sprint 18 in the `Ai Secretary` (JobHuntingAiSecretary V3 /
"Donna") project: a **bounded tool-calling agent** that replaces the one-shot router with one LLM
that sees conversation history + active case + memory, calls allowlisted tools in a hard-capped
loop, pauses for human approval before every write, and composes a natural reply. Ship it **behind
a flag** (`USE_DONNA_AGENT`, default false) with the existing router kept as the rollback path.

Stack: LangChain + LangGraph + SQLAlchemy async + PostgreSQL/pgvector; LLM = Gemini via
`langchain-google-genai`. Python 3.11 in production (3.9 locally). **Do not code LangGraph/LangChain
from memory — open the installed-version docs in `REFERENCES.md` and record what you used.**

## Mandatory reading before coding (in order)

1. `docs/ARCHITECTURE_LOCK.md` v2 — **obey all 6 Bounded Agent Rules.**
2. `sprints/sprint_18_.../GOAL.md`, `DECISIONS.md`, `REFERENCES.md`, `HANDOFF.md` (has the
   TASK 003/004 tool + resolver I/O shapes), `TASK_005_BOUNDED_TOOL_CALLING_AGENT_CORE.md`.
3. `app/graphs/donna_graph.py` — study these EXACT functions and copy their patterns:
   `_default_checkpointer_for` (line ~230), `DonnaGraphTestHarness.__init__` (~265),
   `handle_message` (~299), `handle_callback` (~341), `_thread_key` (~499),
   `_state_after_interrupt_if_needed` (~519, async + `aget_state`), `_approval_node` /
   `_approval_interrupt_payload` (~885), the `interrupt()` + `Command(resume=...)` usage (~319, ~373, ~844, ~890).
4. `app/agent/jobhunter_agent.py` `_handle_with_donna_graph` (~705) — how planner, conversational_llm,
   extractor, config, conversation_history, checkpointer, session_factory are threaded.
5. `app/presentation/buttons.py` (`ButtonSpec`, `build_interrupt_keyboard`) and
   `app/transport/telegram_callbacks.py` (callback parsing — read the Live-Only Traps below).
6. `tests/e2e/test_donna_graph_native_interrupts_py311.py` — mirror this for your approval-resume test.

Then run `git status` / `git diff --stat` and read the real files.

## ⚠️ LIVE-ONLY TRAPS — these pass all tests but break the real bot. Get them RIGHT.

The test suite uses `InMemorySaver` + stubbed LLMs, so the following bugs are **invisible to tests**
and only crash against the live `AsyncPostgresSaver` + real Telegram. Four of these already happened
once. Do not reintroduce them.

1. **Checkpointer reads MUST be async.** Never call `graph.get_state(config)` (sync) — it raises
   `asyncio.InvalidStateError` against `AsyncPostgresSaver`. Always
   `await graph.aget_state(config)` and `await graph.ainvoke(...)`. Copy
   `_state_after_interrupt_if_needed` (it is already async).
2. **Thread IDs must use `_`, never `:`.** `thread_id` is embedded as the last segment of Telegram
   `callback_data` = `agent:<domain>:<action>:<thread_id>`, which `telegram_callbacks.py` parses with
   `data.split(":")` taking `parts[3]`. A `:` inside the thread_id truncates it and every
   Confirm/Cancel breaks. Reuse `_thread_key` (it uses `_` and caps length). Also `callback_data`
   must start with `agent:` and be ≤64 bytes.
3. **Buttons must be typed `ButtonSpec`, never plain dicts.** `telegram_delivery._build_markup`
   calls `btn.validate()`. Build approval buttons with `build_interrupt_keyboard(thread_id)` (returns
   `List[List[ButtonSpec]]`). Plain dicts raise `AttributeError: 'dict' object has no attribute 'validate'` — live only.
4. **Share the checkpointer across harness/graph instances.** The adapter builds a new graph object
   per request; a fresh `InMemorySaver()` each time loses the interrupt state between the message that
   creates the interrupt and the callback that resumes it. Use `_default_checkpointer_for(...)` (or the
   injected process checkpointer) exactly as the current graph does — never `InMemorySaver()` inline.
5. **Approval interrupt payload must be JSON-serializable.** No ORM objects, datetimes-as-objects, or
   Pydantic models inside the `interrupt(...)` payload — normalize to str/int/bool/list/dict first
   (dates as ISO strings). `AsyncPostgresSaver` must serialize it.
6. **Native interrupts are gated on Python ≥ 3.11** (`native_interrupts_enabled = sys.version_info >=
   (3,11)`). Follow the existing gating; on 3.9 the fallback path must still work.

## Frozen interfaces — everything you bind already exists. Import and call; do NOT modify these files.

Tools (each `Tool(session_maker_or_factory).execute(Input) -> Output`, request-scoped session +
idempotency inside — you do NOT open sessions for them):

```
SaveApplicationNoteTool(session_maker).execute(SaveApplicationNoteInput{
    user_id, chat_id, message_id, raw_text, extraction: ApplicationExtraction,
    resolved_context: ContextResolution}) -> {success, job_id?, needs_user_input, clarification_options[], warnings[]}
UpdateCaseTool(session_maker).execute(UpdateCaseInput{user_id,chat_id,message_id, job_id,
    event_type, summary, content?, job_field_updates={}}) -> {success, job_id?, event_id?, applied_updates{}, warnings[]}
CloseCaseTool(session_maker).execute(CloseCaseInput{..., job_id, status="closed"}) -> {success, job_id?, event_id?, warnings[]}
DeleteCaseTool(session_maker).execute(DeleteCaseInput{..., job_id}) -> {success, deleted: bool, warnings[]}   # destructive: approval REQUIRED
CreateReminderTool(session_maker).execute(CreateReminderInput{user_id,chat_id,message_id, task,
    time_text?, target_company_hint?, target_job_id?, source_summary?, timezone="Europe/London"}) -> {success, reminder_id?, display_time?, needs_user_input, interrupt_type?, warnings[]}
ReminderActionTool(session_maker).execute(ReminderActionInput{user_id,chat_id,message_id,
    action_type in {mark_done,cancel,edit_time,view_context,delete}, callback_reminder_id?, reply_reminder_id?, new_time_utc?}) -> {success, action_performed?, context_data{}, warnings[]}
ListOpenApplicationsTool(session_maker).execute(ListOpenApplicationsInput{user_id, limit=10}) -> {success, ...}
ReadApplicationMemoryTool(session_maker)  # existing read tool — see app/tools/read_application_memory.py
```

Intelligence (pure, no DB writes):
```
ApplicationExtractor(llm=?, config=?).extract(text, *, now_local=None, timezone="Europe/London", known_companies=None) -> ApplicationExtraction
  # or ApplicationExtractor.from_config(config). Fields incl: is_job_application, company_name, role_title,
  #   status, location, work_mode, event_type, next_action, next_action_at_local, confidence, ...
CaseResolver(session_factory, config, llm=None).resolve(*, message_text, extraction=None,
    explicit_company=None, reply_company=None, active_job_id=None) -> CaseResolution{job_id?, company_name?,
    source in explicit|reply|active|alias|semantic|llm|ambiguous|none, confidence, candidates[], needs_clarification}
```

LLM factory: `app/ai/llm_factory.py` — `get_routing_llm/get_extraction_llm/get_conversational_llm(config)`;
use `llm.bind_tools([...])` for the agent LLM. Idempotency/audit helpers: `app/memory/idempotency.py`,
`app/memory/action_history.py`. Buttons: `app/presentation/buttons.py`.

## Allowed files (create/edit ONLY these)

```text
app/graphs/donna_agent.py                    (new: the bounded tool-calling graph + harness)
app/graphs/agent_tools.py                    (new: LangChain tool wrappers + READ/WRITE + requires_approval markers)
app/agent/jobhunter_agent.py                 (EDIT: route to the new agent when USE_DONNA_AGENT is on; thread deps)
app/graphs/donna_graph.py                    (KEEP as fallback — do NOT delete/break; touch only if strictly needed, note why)
tests/e2e/test_donna_agent_tool_calling.py   (new)
tests/agent/test_agent_flag_routing.py       (new)
docs/RUNTIME_CONFIGURATION.md, docs/PRODUCTION_RUNBOOK.md  (document USE_DONNA_AGENT + rollback)
```

`config.use_donna_agent` and `config.donna_max_agent_iterations` **already exist** in `app/config.py`
(env `USE_DONNA_AGENT` default false, `DONNA_MAX_AGENT_ITERATIONS` default 4) — just read them.

## Forbidden files / actions (hard stop)

- Do NOT edit: `app/config.py`, `app/db/models.py`, `app/db/repositories.py`, `app/main.py`,
  `app/tools/*` (the tools are frozen), `app/ai/extraction.py|case_resolver.py|embeddings.py`,
  `.env`, any migration. If you think you must, STOP and write the reason in HANDOFF instead.
- Do NOT remove or regress the existing DonnaGraph router path (it is the rollback).
- Do NOT let the LLM call non-allowlisted tools, run arbitrary code, or write the DB directly —
  writes happen ONLY in the tool node, ONLY after approval.
- Do NOT let the loop run unbounded — enforce `donna_max_agent_iterations`.
- Do NOT print secrets or leak internal state (raw tool JSON, stack traces, prompts) to the user.

## Graph shape (`app/graphs/donna_agent.py`)

State extends the DonnaGraph idea: `messages` (LangChain message list), `iteration: int`,
`active_job_id`, `pending_tool_call`, plus identity/thread fields. Nodes/edges:

```text
START -> context_retrieval -> agent
agent (llm.bind_tools) -> route_after_agent:
    no tool_calls            -> final_response
    iteration >= MAX         -> final_response          (forced stop)
    next tool is READ-only   -> tool_execution
    next tool is WRITE       -> approval_interrupt
approval_interrupt -> approve -> tool_execution ; reject -> agent (inform it the user declined)
tool_execution -> observation -> agent   (increment iteration; append ToolMessage)
final_response -> response_guardrail -> persistence -> END
```

- `context_retrieval`: seed system prompt (persona + tool list + safety), inject `conversation_history`
  (already provided by the adapter), set `active_job_id` via `CaseResolver`, build a compact memory snapshot.
- `agent`: `llm.bind_tools(tools).ainvoke(messages)`, append AI message, read `.tool_calls`.
- `route_after_agent`: bounded logic above; MAX = `config.donna_max_agent_iterations`.
- `approval_interrupt`: `interrupt(payload)` — JSON-safe (Trap #5), payload has action type, a
  human-readable summary, normalized args, and `build_interrupt_keyboard(thread_id)` buttons (Trap #3).
  Resume with `Command(resume={"decision": "approve"|"reject", ...})`. Reuse the exact interrupt/resume
  mechanics already in `donna_graph.py` (Traps #1,#2,#4).
- `tool_execution`: invoke the real frozen tool with idempotency; append a `ToolMessage`; `iteration += 1`.
- `final_response`: compose Donna's natural reply in the user's language, no internal leakage; attach
  buttons if a proposal is pending. If iteration cap hit with unfinished work, ask a safe clarification,
  don't loop.
- `response_guardrail` + `persistence`: reuse existing sanitize + timeline/pending persistence.

## Approval boundary (critical)

- READ tools (`read_memory`, `list_inventory`, `resolve_case`, `extract_application`) run immediately.
- WRITE tools (`save_application`, `update_case`, `create_reminder`, `reminder_action` cancel/delete,
  `close_case`, `delete_case`) ALWAYS pause at `approval_interrupt` first. `delete_case` is destructive —
  never auto-run.
- EXCEPTION: if the user's current message IS the explicit confirmation of a just-proposed write
  (pressing Confirm, or replying "yes"), the resume path executes. Same interrupt/resume machinery as
  reminders today.
- Duplicate approvals are safe (tools dedupe by idempotency key).

## Flag routing + fallback (`jobhunter_agent.py`)

- `USE_DONNA_GRAPH` stays the outer switch. When it's on AND `config.use_donna_agent` is true, route
  `_handle_with_donna_graph` to the new agent; else the current Sprint 17.5 router path runs unchanged.
- Thread the SAME deps the current adapter threads: process checkpointer, session_factory, planner
  (fallback), `self._get_donna_extractor()`, a `CaseResolver`, conversational LLM, conversation_history, config.
- If the agent LLM is unavailable or errors mid-turn, fall back to the existing router path or a safe
  conversational reply. Never crash the turn.

## Tests (deterministic — no real network; file-backed SQLite; fake tool-calling LLM)

- `tests/e2e/test_donna_agent_tool_calling.py`: a fake LLM that returns scripted `tool_calls` then a
  final message. Cover: JD → `extract_application` then propose `save_application` (approval) → on
  approve, one structured Job saved (idempotent on duplicate approve); "I emailed Steel Door" →
  `resolve_case` → propose `update_case` → on approve, one JobEvent+field update; "remind me tomorrow
  at 10" → propose `create_reminder` → approve; "close the Steel Door case" → propose `close_case` →
  approve; casual message → no tools, natural reply using history; **iteration cap enforced (forced
  stop yields a safe reply)**; **no write executes without an approval resume**; no internal leak.
- `tests/agent/test_agent_flag_routing.py`: flag off → old path object/behavior; flag on → new graph.
- Extend the native-interrupt py311 test to cover an agent WRITE approval→resume against a real
  checkpointer path (mirror `tests/e2e/test_donna_graph_native_interrupts_py311.py`).

## Definition of done

- With `USE_DONNA_AGENT=false`, behavior is byte-for-byte the current Sprint 17.5 path (regression-safe).
- New tests green; full suite still green: `.venv/bin/python -m pytest -q`.
- `.venv/bin/python scripts/secret_scan.py` clean; `.venv/bin/python scripts/run_all_debug_checks.py` OK.
- Only Allowed files touched; no Forbidden file changed; no migration created.
- Every one of the 6 Live-Only Traps demonstrably avoided (grep your diff: no sync `get_state(`, no
  `InMemorySaver()` inline in the new graph, no `:` built into any thread_id, no dict passed where a
  `ButtonSpec` is expected, interrupt payloads JSON-safe).
- Update `STATUS.md`/`HANDOFF.md`: TASK 005 → DONE with the graph node list, state shape, flag names,
  and the approval-payload schema (so TASK 006/007/008 build on stable contracts). If you cannot edit
  those docs under your allowlist, put the same content in a new
  `sprints/sprint_18_.../TASK_005_HANDBACK.md` and say so.

## Safety (every step)

No secrets in code/logs/commits. One poller (this task is request/response only — do not start any
poller or worker). Every write idempotent + audited + approval-gated. Bounded loop. Behind a reversible
flag with the old router as the untouched rollback. Tests use temp SQLite; never touch real data.
