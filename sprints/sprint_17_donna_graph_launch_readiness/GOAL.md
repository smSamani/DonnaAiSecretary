# Sprint 17 - DonnaGraph Launch Readiness

## Goal

Make Ai Secretary / JobHuntingAiSecretary V3 fully ready for launch by safely moving DonnaGraph from local-ready to launch-ready.

Sprint 16 ended with verdict `LOCAL LANGGRAPH READY`. Sprint 17 must close the remaining launch blockers:

- native LangGraph interrupt/resume validation under Python 3.11+;
- production-grade checkpoint persistence for DonnaGraph;
- server runtime alignment with the validated Python/dependency path;
- disabled-by-default production wiring behind `USE_DONNA_GRAPH`;
- server dry-run and local validation;
- controlled live beta enablement;
- live beta acceptance testing;
- final launch readiness verdict and rollback plan.

## Why This Sprint Exists

The project has already built the hard parts: V3 infrastructure, tools, DB persistence, Telegram guards, request-scoped sessions, idempotency, a real LangGraph DonnaGraph, acceptance tests, and a local `JobHunterAgent` adapter.

What remains is not another redesign. What remains is the disciplined rollout work that turns the local DonnaGraph implementation into a launch-ready runtime.

Sprint 17 exists to finish that bridge without gambling with the live bot.

## Mandatory Documentation Gate

Before executing any Sprint 17 task, the AI must perform real-time web review of the latest official LangChain and LangGraph documentation relevant to that task.

The AI must not rely on prior memory for LangChain/LangGraph framework behavior. It must use current official documentation and record:

- URLs reviewed;
- date/time of review;
- key findings relevant to the task;
- current APIs or runtime patterns that must be used;
- any version-specific or deployment-specific notes.

Baseline official references:

- LangChain agents: `https://docs.langchain.com/oss/python/langchain/agents`
- LangGraph overview: `https://docs.langchain.com/oss/python/langgraph/overview`
- LangGraph Graph API: `https://docs.langchain.com/oss/python/langgraph/graph-api`
- LangGraph persistence: `https://docs.langchain.com/oss/python/langgraph/persistence`
- LangGraph checkpointers: `https://docs.langchain.com/oss/python/langgraph/persistence`
- LangGraph interrupts: `https://docs.langchain.com/oss/python/langgraph/interrupts`
- LangSmith observability: `https://docs.langchain.com/langsmith/observability`

Task-specific official docs may include:

- LangGraph deployment;
- LangGraph testing;
- LangGraph fault tolerance;
- LangGraph streaming/events;
- LangChain middleware;
- LangChain human-in-the-loop;
- LangChain short-term memory;
- LangChain context engineering.

## Scope

- Validate DonnaGraph native interrupts under Python 3.11+.
- Define and validate DonnaGraph production checkpointer wiring.
- Align server runtime with validated local runtime.
- Deploy V3 code safely with DonnaGraph disabled first.
- Run server-side deterministic validation.
- Enable DonnaGraph only behind `USE_DONNA_GRAPH`.
- Run controlled live beta tests from the allowed Telegram user.
- Produce a final launch readiness report.

## Out Of Scope

- No unbounded ReAct loop.
- No dynamic tool invention.
- No V1 fallback.
- No direct DB writes from Telegram handlers.
- No unrelated server cleanup.
- No unrelated product features.
- No deleting PostgreSQL data.
- No changing firewall/security groups.
- No enabling DonnaGraph by default without explicit task gate.

## Completion Criteria

By the end of Sprint 17:

- DonnaGraph native interrupt/resume is validated on Python 3.11+.
- DonnaGraph uses a production-grade durable checkpointer strategy or a documented equivalent launch-safe path.
- Server runtime is aligned with the validated DonnaGraph path.
- Code is deployed with secrets protected and old V1/V2 still absent.
- `USE_DONNA_GRAPH` rollout is reversible by environment flag.
- Live beta tests pass for:
  - casual Finglish/Persian;
  - messy reminder;
  - missing time follow-up;
  - confirm reminder;
  - duplicate confirm;
  - cancel reminder;
  - mark done;
  - save note;
  - read memory;
  - list inventory;
  - unsupported/risky request.
- `scripts/run_all_debug_checks.py` passes locally and on server.
- `scripts/secret_scan.py` passes locally and on server.
- Final report states one verdict:
  - `LAUNCH BLOCKED`
  - `LIVE BETA READY`
  - `LAUNCH READY`

## Safety Rules

- Do not print secrets.
- Do not print `.env`.
- Do not expose Telegram tokens, Gemini keys, DB URLs, passwords, or private keys.
- Only one Telegram poller may run per bot token.
- Do not deploy with `USE_DONNA_GRAPH=true` until the explicit rollout task.
- Do not claim launch readiness unless the final acceptance gate actually passes.
