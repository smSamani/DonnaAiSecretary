# TASK 006 - Complete Graph-Owned Tool Execution Coverage

## Status

Completed.

Completed on 2026-07-08.

Official docs reviewed before implementation:

- `https://docs.langchain.com/oss/python/langchain/tools`
- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`

Implementation notes:

- DonnaGraph now routes tool execution through a graph-owned allowlisted registry map.
- Unsupported/dynamic tool names return a safe unsupported result and do not execute code.
- `list_inventory` can now be selected by DonnaGraph deterministic planning or controlled planner output.
- `list_inventory` executes through `ListOpenApplicationsTool` with request-scoped sessions when `use_real_tools=True`.
- Tool observations flow through the existing observation node and final response node.
- Added DB-backed DonnaGraph list-inventory E2E coverage.
- Added controlled planner list-inventory selection coverage.

Deferred:

- Reminder Edit Time persistence remains deferred. The low-level `ReminderActionTool` can accept `new_time_utc`, but DonnaGraph does not yet have a complete pending edit-time resume workflow, natural time parsing policy, or confirmation semantics for that action. Implementing only the write would be fragile.

## Goal

Ensure all supported Donna actions execute through the graph-owned allowlisted tool execution node, including remaining incomplete tools.

## Mandatory Pre-Implementation Web Research

Before editing code, the AI must perform real-time official docs review.

Required official references:

- `https://docs.langchain.com/oss/python/langchain/tools`
- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`

The AI must record:

- Current tool definition guidance.
- Current tool context guidance.
- Current human approval guidance for sensitive tools.
- Current graph node/edge guidance for tool execution.

## Current Tool Coverage

Already DB-backed in DonnaGraph harness mode:

- `create_reminder`
- `reminder_action` for Mark Done / Cancel Reminder
- `save_note`
- `read_memory`

Missing/incomplete:

- `list_inventory`
- reminder Edit Time persistence
- graph-owned tool registry enforcement

## Local Files To Inspect

- `app/graphs/donna_graph.py`
- `app/tools/list_inventory.py`
- `app/tools/reminder_actions.py`
- `app/tools/create_reminder.py`
- `app/agent/tool_registry.py`
- `tests/tools/test_list_inventory.py`
- `tests/e2e/test_donna_graph_db_tools.py`
- `tests/acceptance/test_donna_agent_loop_acceptance.py`

## Work Required

1. Add `list_inventory` planner selection and graph-owned execution if low-risk.
2. Add DB-backed reminder Edit Time persistence if existing repository/tool support is adequate.
3. If Edit Time requires new domain design, document and defer rather than implementing fragile behavior.
4. Enforce all tool names through an allowlist.
5. Ensure tool execution uses request-scoped sessions.
6. Ensure tool observations flow to final response node.

## Acceptance Criteria

- No unsupported tool can execute.
- `list_inventory` is graph-selected and DB-backed or explicitly documented as deferred.
- Edit Time is DB-backed or explicitly documented as deferred.
- Existing core tool E2E tests pass.
- No direct DB writes from Telegram handlers.

## Validation

Run:

```bash
source .venv/bin/activate && python3 -m pytest tests/e2e/test_donna_graph_db_tools.py -q
source .venv/bin/activate && python3 -m pytest tests/tools -q
source .venv/bin/activate && python3 -m pytest tests/acceptance -q
source .venv/bin/activate && python3 scripts/secret_scan.py
```

## Stop Condition

Stop after graph-owned tool coverage is complete or documented. Do not deploy.
