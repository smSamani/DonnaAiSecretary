# Donna LangGraph Compliance Audit

## Review Metadata

- Review date/time: 2026-07-08 06:49 BST
- Sprint: Sprint 16 - LangGraph Agent Loop Alignment
- Scope: TASK 001 baseline plus TASK 002 StateGraph conversion result
- Runtime impact: local only; no Telegram wiring, no deployment, no `USE_DONNA_GRAPH` default change

## Official Documentation Reviewed

- LangChain overview: `https://docs.langchain.com/oss/python/langchain/overview`
- LangChain agents: `https://docs.langchain.com/oss/python/langchain/agents`
- LangGraph overview: `https://docs.langchain.com/oss/python/langgraph/overview`
- LangGraph Graph API: `https://docs.langchain.com/oss/python/langgraph/graph-api`
- LangGraph persistence: `https://docs.langchain.com/oss/python/langgraph/persistence`
- LangGraph interrupts: `https://docs.langchain.com/oss/python/langgraph/interrupts`

## Official Docs Findings

- LangChain defines an agent as a model using tools in a loop until a task is complete, wrapped by a harness that supplies prompts, tools, middleware, and state/context.
- LangGraph is the lower-level orchestration runtime for long-running, stateful agent workflows.
- A real LangGraph graph must define state, nodes, edges, conditional transitions, and compile the graph before invocation.
- Durable LangGraph persistence is tied to a checkpointer and runtime config such as `configurable.thread_id`.
- Human-in-the-loop approval/clarification should eventually use LangGraph interrupt/resume semantics. Side effects before interrupts must be idempotent or avoided because interrupted nodes may rerun on resume.

## TASK 001 Baseline

Before TASK 002, `app/graphs/donna_graph.py` was a custom Python harness/workflow, not a real LangGraph graph.

Present before conversion:

- `DonnaGraphState`
- deterministic planner behavior
- explicit tool execution helper boundary
- DB-backed tool adapters for reminders, memory reads, and note saves
- `pending_clarifications` persistence adapter
- local `JobHunterAgent` adapter behind feature flag

Missing before conversion:

- `StateGraph(DonnaGraphState)`
- `START` / `END`
- `add_node`
- `add_edge`
- `add_conditional_edges`
- `compile`
- compiled graph invocation from `handle_message` / `handle_callback`
- LangGraph `configurable.thread_id`
- LangGraph-native checkpointer persistence
- LangGraph interrupt/resume for clarification and approval

## TASK 002 Conversion Result

`app/graphs/donna_graph.py` now uses actual LangGraph APIs:

- `from langgraph.graph import END, START, StateGraph`
- `StateGraph(DonnaGraphState)`
- `add_node`
- `add_edge`
- `add_conditional_edges`
- `compile`
- graph `ainvoke(...)` from the local harness
- `config={"configurable": {"thread_id": ...}}`

The conversion preserved the existing local harness API:

- `create_donna_graph_test_harness(...)`
- `handle_message(...)`
- `handle_callback(...)`
- `seed_reminder(...)`
- `seed_application_memory(...)`

It also added graph exports for future migration tests:

- `create_donna_graph_app(...)`
- `create_donna_graph(...)`

## Current Component Map

| Official Agent Component | Current Project State |
| --- | --- |
| User | Telegram/user inputs are represented in local harness state and existing transport. |
| Prompt + Messages | Partially present; DonnaGraph still lacks a unified graph-owned prompt/message context pipeline. |
| Harness | DonnaGraph local harness now invokes compiled LangGraph apps; live runtime remains `JobHunterAgent` by default. |
| Model | Not yet graph-owned inside DonnaGraph; deterministic planner remains for local acceptance behavior. |
| Middleware | Not yet a LangChain middleware stack; sanitization exists as helper/final response invariant. |
| State | `DonnaGraphState` exists and flows through compiled `StateGraph`. |
| Agent Loop | Controlled graph loop exists structurally, but not yet a model-backed Think -> Tool -> Think loop. |
| Tools | Allowlisted tool execution node exists for local harness, including DB-backed adapters when enabled. |
| Output | Final response node exists and sanitizes known internal leak terms. |

## Existing Real LangGraph Workflows

These modules already use real LangGraph `StateGraph` patterns:

- `app/graphs/reminder_graph.py`
- `app/graphs/reminder_action_graph.py`
- `app/graphs/save_note_graph.py`
- `app/graphs/read_memory_graph.py`

DonnaGraph now also uses `StateGraph`, but it is still local-only and feature-flagged away from live Telegram.

## Remaining Missing Components Before Live Rollout

- Production checkpointer wiring for DonnaGraph state snapshots. Local DonnaGraph now supports injected checkpointers and defaults to `InMemorySaver`.
- Native LangGraph interrupt/resume completion for clarification, confirmation, cancel, edit time, and future sensitive writes. DonnaGraph has gated native interrupt nodes, but the current Python 3.9.6 async runtime cannot execute `interrupt()` safely; Python 3.11+ is required for final validation.
- Graph-owned model planning node with structured outputs.
- Graph-owned prompt/message context pipeline.
- Bounded model/tool/model loop with max-iteration guard.
- Graph-level middleware/guardrails for sanitization, retries, logging, and final-response invariants.
- Full allowlisted tool registry node, including `list_inventory`.
- Complete reminder edit-time flow.
- Observability/debug artifacts for graph transitions.
- Live Telegram adapter and rollout gate after all local graph requirements pass.

## Compliance Verdict

TASK 001 baseline confirmed DonnaGraph was previously only a custom harness.

After TASK 002, DonnaGraph is now a real compiled LangGraph `StateGraph` for local harness execution. It is not yet a complete production-ready LangChain/LangGraph agent because checkpointing, interrupts, model-owned planning, middleware, and live rollout gates remain incomplete.

After TASK 003, DonnaGraph has local checkpointer-backed thread state and tests proving checkpoint continuity across separate harness instances.

TASK 004 is blocked for native interrupt completion on the current Python 3.9.6 runtime. The compatibility path remains tested, and native interrupt nodes are present behind a Python 3.11+ gate.

After TASK 005, DonnaGraph has a graph-owned controlled planner node. It calls `DonnaPlanner`, validates `DonnaPlan` structured output, carries compact planner messages/context in graph state, rejects unknown or non-allowlisted tool requests, and preserves deterministic fallback for covered safety-critical flows.

After TASK 006, DonnaGraph tool execution is graph-owned through an allowlisted registry map. `list_inventory` is selectable by planner/deterministic routing and DB-backed through `ListOpenApplicationsTool`. Reminder Edit Time persistence remains deferred until a full edit-time resume workflow is designed.

After TASK 007, DonnaGraph has deterministic middleware-like guardrail nodes before planning and before terminal output. Risky inputs are blocked before planner/tool execution, tool exceptions become safe sanitized responses, and final responses are checked for internal-state leaks, callback payloads, stack traces, and secret-like values.
