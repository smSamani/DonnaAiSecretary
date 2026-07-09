# TASK 009 — Save Note Critical Tests

## Objective

Add tests that make the previous wrong-company save bug impossible.

## Required Tests

```text
active context = Steel Door
input = Company: Driving Test Success Limited
expected = target Driving Test Success Limited
```

```text
active context = Steel Door
input = no explicit company
expected = target Steel Door only if unambiguous
```

```text
input says "new/jadid"
expected = force_new_application
```

```text
bot previously saved wrong company
user says correction
expected = correction flow request or decision path
```

## Acceptance Criteria

- tests fail if active context overrides explicit company;
- tests pass with resolver.
