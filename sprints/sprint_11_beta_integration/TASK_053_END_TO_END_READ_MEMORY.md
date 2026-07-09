# TASK 053 — End-To-End Read Memory

## Objective

Prove the complete read application memory flow works end-to-end.

## Depends On

- TASK 052 complete or test data setup available.
- Read memory tool/graph/card complete.

## Allowed Files

```text
tests/e2e/test_read_memory_e2e.py
scripts/debug_e2e_read_memory.py
scripts/run_all_debug_checks.py
```

Optional if fixing integration bugs:

```text
app/agent/
app/graphs/read_memory_graph.py
app/tools/read_application_memory.py
app/presentation/answer_cards.py
```

## Forbidden Files / Actions

Do not:

- write new business data except test setup;
- call Telegram network in automated tests;
- hallucinate facts;
- add V1 fallback.

## Scenario

Setup:

```text
Saved Steel Door application with contact Jordan and reminder.
```

Input:

```text
What do we know about Steel Door?
```

Expected flow:

```text
AgentRequest
→ JobHunterAgent
→ ReadMemory Graph
→ ReadApplicationMemory Tool
→ DB + semantic retrieval
→ Answer Card
→ AgentResult
```

## Acceptance Criteria

- answer includes saved facts only;
- contact is returned if saved;
- open reminder is returned if saved;
- no DB writes during read;
- ambiguous target returns clarification-ready result;
- no hallucinated details.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/e2e/test_read_memory_e2e.py
python scripts/debug_e2e_read_memory.py
```

## Handoff Update Required

Set next task to:

```text
TASK_054_END_TO_END_REMINDER_CREATE.md
```
