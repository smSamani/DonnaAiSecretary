# Sprint 17 - DonnaGraph Rollout Preparation

## Goal

Prepare DonnaGraph for a future controlled live Telegram rollout without enabling it in production yet.

Sprint 16 ended with verdict `LOCAL LANGGRAPH READY`. Sprint 17 closes the remaining rollout blockers before any live wiring:

- Python 3.11+ native LangGraph interrupt/resume validation.
- Production-grade DonnaGraph checkpoint persistence plan and validation.
- DonnaGraph observability and trace review guidance.
- Rollback-safe `USE_DONNA_GRAPH` rollout procedure.

## Mandatory Documentation Gate

Before executing any Sprint 17 task, perform real-time official documentation review for the relevant LangChain/LangGraph references and record:

- reviewed URLs;
- review date/time;
- key findings;
- APIs or runtime patterns that must be used.

Official references for this sprint:

- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/langsmith/observability`

## Scope

- Local validation only.
- No deployment.
- No server changes.
- No Telegram handler wiring.
- No `USE_DONNA_GRAPH` default change.
- No unbounded ReAct.
- No dynamic tool invention.
- No V1 fallback.

## Completion Criteria

- Native LangGraph interrupt/resume is validated on Python 3.11+ or a blocker is documented honestly.
- DonnaGraph production checkpointer readiness is documented and tested locally where possible.
- Observability guidance exists before rollout.
- A future live rollout can be planned from explicit evidence rather than assumptions.
