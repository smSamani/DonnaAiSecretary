# TASK 004 — Agent Interfaces

## Objective

Implement core Agent data contracts.

## Allowed Files

```text
app/agent/request.py
app/agent/result.py
app/agent/tool_definition.py
app/agent/jobhunter_agent.py
tests/agent/
```

## Requirements

Implement:

- `AgentRequest`
- `AgentResult`
- `ToolDefinition`
- minimal `JobHunterAgent.handle()` skeleton

Do not implement real routing yet.

## Acceptance Criteria

- dataclasses or Pydantic models are typed;
- imports work;
- tests cover construction and defaults;
- no Telegram-specific objects are stored in AgentRequest/AgentResult.
