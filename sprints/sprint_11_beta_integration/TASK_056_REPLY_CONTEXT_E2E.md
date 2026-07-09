# TASK 056 — Reply Context E2E

## Objective

Prove Telegram reply context works end-to-end for note/reminder flows.

## Depends On

- Telegram reply context capture complete.
- Context resolver reply priority implemented.
- Reminder create flow complete.

## Allowed Files

```text
tests/e2e/test_reply_context_e2e.py
scripts/debug_e2e_reply_context.py
scripts/run_all_debug_checks.py
```

Optional if fixing integration bugs:

```text
app/transport/
app/memory/context_resolver.py
app/memory/conversation_timeline.py
app/graphs/reminder_graph.py
```

## Forbidden Files / Actions

Do not:

- call real Telegram network in tests;
- add new product features;
- add V1 fallback.

## Scenario 1 — Reply To Note

```text
Bot/user note card is related to Driving Test Success Limited.
User replies: remind me about this tomorrow at 9
Expected: reminder linked to Driving Test Success Limited.
```

## Scenario 2 — Reply To Reminder

```text
User replies to reminder card: mark done
Expected: that exact reminder is marked done.
```

## Scenario 3 — Reply Beats Active Context

```text
active context = Steel Door
reply context = Driving Test
input = remind me about this tomorrow
expected = Driving Test
```

## Acceptance Criteria

- reply metadata preserved;
- reply target used correctly;
- active context does not override reply context;
- ambiguous reply asks clarification;
- E2E tests pass.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/e2e/test_reply_context_e2e.py
python scripts/debug_e2e_reply_context.py
```

## Handoff Update Required

Set next task to:

```text
TASK_057_BETA_ACCEPTANCE_REVIEW.md
```
