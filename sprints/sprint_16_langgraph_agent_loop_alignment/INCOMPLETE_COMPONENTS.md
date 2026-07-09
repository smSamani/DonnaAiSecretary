# Sprint 16 Incomplete And Missing Components

This file lists known gaps before final Donna Agent Loop implementation.

## Architecture Gaps

1. DonnaGraph needs production checkpointer wiring, likely `AsyncPostgresSaver`, before live rollout.
2. Native LangGraph interrupt/resume completion is blocked on the current Python 3.9.6 async runtime.
3. Callback resume semantics still use the compatibility harness/state-store path on Python 3.9 rather than native LangGraph `Command(resume=...)`.

## Architecture Items Completed In TASK 002

1. `app/graphs/donna_graph.py` now uses a real LangGraph `StateGraph`.
2. DonnaGraph now uses `add_node`, `add_edge`, `add_conditional_edges`, and `compile`.
3. DonnaGraph now uses LangGraph `START` / `END`.
4. DonnaGraph now runs local message and callback paths through compiled graph apps.
5. DonnaGraph now passes LangGraph `configurable.thread_id` during local graph invocation.
6. DonnaGraph now defaults to a local `InMemorySaver` checkpointer and accepts injected checkpointers.
7. DonnaGraph checkpoint state now restores pending reminder workflow data across separate local harness instances.

## Agent Harness Gaps

1. DonnaGraph has a graph-owned controlled planner node, but its model-backed planning coverage is still partial.
2. The live runtime still uses `JobHunterAgent` planner/router/workflow paths by default.
3. `USE_DONNA_GRAPH` is disabled by default and must remain disabled until conversion is complete.
4. No official LangChain `create_agent` harness is used; this is acceptable only if the real LangGraph graph remains the harness.

## Model And Reasoning Gaps

1. No bounded graph-owned `Think -> Tool -> Think` loop.
2. No model reflection node after tool observation.
3. Central structured planner output exists through `DonnaPlan`, but final-response reflection still lacks structured schema.
4. No model-call retry/fallback middleware specifically attached to DonnaGraph.
5. Confidence and ambiguity handling exists in the planner node, but dedicated graph transition tests should be expanded.

## Tool Coverage Gaps

1. Reminder Edit Time asks a natural follow-up but does not persist the changed reminder time.
2. Tool execution is graph-owned and allowlisted, but its implementation still delegates to helper adapters.
3. Tool observations are fed into deterministic final response handling, but not yet into a model reflection node.

## Tool Items Completed In TASK 006

1. `list_inventory` is now graph-selected inside DonnaGraph.
2. `list_inventory` is DB-backed through `ListOpenApplicationsTool` when `use_real_tools=True`.
3. Tool execution now runs through a graph-owned allowlisted registry map.
4. Unsupported/dynamic tool names return safe unsupported results and do not execute code.

## State And Memory Gaps

1. DonnaGraph state persistence uses `pending_clarifications` as a manual adapter, not LangGraph checkpointer state.
2. Short-term conversation memory is not graph-owned.
3. Message history is not represented in DonnaGraph state as LangChain/LangGraph messages.
4. Context retrieval is minimal and not a full graph-owned context engineering node.
5. Reply context is deterministic and not integrated with a graph-owned memory/context strategy.
6. Long-term memory and semantic retrieval exist in tools but are not orchestrated by DonnaGraph context policy.

## Human-In-The-Loop Gaps

1. Confirm reminder has a gated native interrupt node, but Python 3.11+ validation is still required.
2. Cancel reminder has a compatibility reject path; native `Command(resume=...)` reject validation is still required.
3. Mark Done approval policy is not centrally modeled as graph HITL.
4. Edit Time is not a complete interrupt/resume workflow.
5. Duplicate approval/callback safety exists, but not through LangGraph interrupt IDs on the current Python 3.9 path.

## Middleware And Guardrail Gaps

1. No LangChain middleware stack for DonnaGraph.
2. No graph-level model retry middleware.
3. No graph-level max-iteration guard for a future bounded model/tool loop.

## Middleware And Guardrail Items Completed In TASK 007

1. DonnaGraph has deterministic input guardrails before planner execution.
2. DonnaGraph has final response guardrails before user-facing output.
3. Tool execution failures are caught and converted to safe sanitized responses.
4. Final response sanitization blocks internal state terms, callback payload leaks, stack traces, and secret-like values.

## Integration Gaps

1. DonnaGraph is not wired into live Telegram.
2. `JobHunterAgent` adapter exists, is local-only, is disabled by default, and has expanded TASK 008 regression coverage.
3. Telegram handlers do not yet render LangGraph interrupt payloads directly.
4. No live beta validation of DonnaGraph path.
5. No rollout runbook for enabling `USE_DONNA_GRAPH` safely.

## Observability Gaps

1. No LangSmith tracing requirement is implemented for DonnaGraph.
2. No graph trace review checklist exists.
3. No graph transition snapshot artifact is produced by debug scripts.
4. No dedicated DonnaGraph architecture compliance script exists.

## Observability Items Completed In TASK 009

1. Created `docs/DONNA_LANGGRAPH_ROLLOUT_READINESS.md`.
2. Documented official LangSmith observability findings.
3. Documented a conservative local readiness verdict and rollout preconditions.

## Documentation Gaps

1. Sprint 15 docs document the harness phases, but do not yet declare the final StateGraph conversion complete.
2. Production runbook does not include DonnaGraph rollout instructions.
3. Acceptance criteria do not yet require checking actual LangGraph API usage.
4. Final post-conversion rollout readiness report now exists, but production runbook rollout instructions remain pending.
