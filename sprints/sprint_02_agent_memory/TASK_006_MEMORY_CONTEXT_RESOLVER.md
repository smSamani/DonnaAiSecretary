# TASK 006 — Memory Context Resolver

## Objective

Implement the first version of context resolution rules.

## Allowed Files

```text
app/memory/context_resolver.py
app/memory/working_memory.py
app/agent/policies.py
tests/memory/
```

## Critical Rule

```text
Explicit company in current message beats active company.
```

## Requirements

Create a resolver that can evaluate:

- explicit company hint;
- reply context;
- active working memory company;
- ambiguity;
- ask-user flag.

## Acceptance Criteria

Tests must prove:

```text
active context = Steel Door
message company = Driving Test Success Limited
result = Driving Test Success Limited
source = explicit_message
```

and:

```text
active context = Steel Door
message has no company
result = Steel Door
source = working_memory
```

Do not connect DB yet unless task is updated.
