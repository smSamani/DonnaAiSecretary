# TASK 046 — Context Switch Test Suite

## Objective

Create a comprehensive test suite that prevents wrong-company saves and context confusion.

## Depends On

- ContextResolver implemented.
- Save-note tool/graph implemented.
- Reply context support implemented or interface-ready.

## Allowed Files

```text
tests/memory/test_context_switching.py
tests/integration/test_context_switch_flows.py
scripts/debug_context_switch.py
scripts/run_all_debug_checks.py
```

## Forbidden Files / Actions

Do not:

- implement new product features;
- add Telegram network calls;
- add V1 fallback.

## Required Test Cases

### Explicit Company Beats Active Context

```text
active context = Steel Door
input = Company: Driving Test Success Limited
expected = Driving Test Success Limited
```

### Reply Context Beats Generic Active Context

```text
active context = Steel Door
reply context = Driving Test note
input = remind me about this tomorrow
expected = Driving Test context
```

### Current Message New Company Creates New App

```text
previous active = Steel Door
new structured note company = Another Company
expected = new or matched Another Company job
```

### Correction Flow

```text
previous save wrong target
user = "no this is new"
expected = correction path detects previous payload and corrected target
```

### Ambiguous Target Asks User

```text
two similar companies
input has unclear "them"
expected = clarification required
```

## Acceptance Criteria

- tests fail if active context overrides explicit company;
- tests prove reply context works;
- tests prove ambiguity does not cause unsafe write;
- debug script prints sanitized context resolution examples.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/memory/test_context_switching.py tests/integration/test_context_switch_flows.py
python scripts/debug_context_switch.py
```

## Handoff Update Required

Set next task to:

```text
TASK_047_IDEMPOTENCY_TEST_SUITE.md
```
