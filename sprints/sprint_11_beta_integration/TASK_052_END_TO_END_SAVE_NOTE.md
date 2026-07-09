# TASK 052 — End-To-End Save Note

## Objective

Prove the complete save application note flow works end-to-end.

## Depends On

- Sprint 05 complete.
- Sprint 06 save-note tool complete.
- Sprint 07 save-note graph complete.
- Sprint 08 Telegram transport interface complete.
- Sprint 09 note cards complete.

## Allowed Files

```text
tests/e2e/test_save_note_e2e.py
scripts/debug_e2e_save_note.py
scripts/run_all_debug_checks.py
```

Optional if fixing integration bugs:

```text
app/agent/
app/graphs/save_note_graph.py
app/tools/save_application_note.py
app/presentation/note_cards.py
```

## Forbidden Files / Actions

Do not:

- redesign architecture;
- add new product scope;
- add V1 fallback;
- require real Telegram network call in automated tests.

## Scenario

Input:

```text
Company
Driving Test Success Limited
Role
Technical Development Executive
Location
Rugeley, Staffordshire (On-site)
Focus
Technical Support • Digital Platforms • Data Analysis • Process Improvement
Best Experience
Apple Golshan (IT Support & Pricing Automation)
Best Project
AI-Powered Discharge Decision Support Platform
```

Expected flow:

```text
AgentRequest
→ JobHunterAgent
→ Memory Manager / Context Resolver
→ Save Note Graph
→ SaveApplicationNote Tool
→ Repositories
→ PostgreSQL records
→ Note Card
→ AgentResult
```

Expected DB writes:

```text
jobs
raw_inputs
job_events
job_chunks if enabled
conversation_timeline
durable_action_history
```

## Critical Assertion

```text
If active context is Steel Door, this still saves under Driving Test Success Limited.
```

## Acceptance Criteria

- E2E test passes;
- note card returned;
- job saved under explicit company;
- action history recorded;
- duplicate same request is idempotent;
- no Telegram network required.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/e2e/test_save_note_e2e.py
python scripts/debug_e2e_save_note.py
```

## Handoff Update Required

Set next task to:

```text
TASK_053_END_TO_END_READ_MEMORY.md
```
