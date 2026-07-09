# Model Independence Protocol

This project must continue safely across:

- GLM 5.2 High / Max
- ChatGPT 5.5 Codex low / medium / high / extra-high
- Gemini Pro / Flash inside Antigravity
- Claude Sonnet inside Antigravity
- ZCode or other coding assistants

## Core Principle

No chat history is required.

Every model should be able to continue from:

```text
Markdown control files
+ repository files
+ git diff
+ tests
```

## Required Behavior For Every Model

Before coding:

1. Read current task files.
2. Inspect repository state.
3. Confirm the exact scope internally.
4. Modify only allowed files.
5. Run relevant tests or explain why not.
6. Update status and handoff files.

## External Research Rule

If a model does not know how to implement something, or if a library/version/API may have changed, it must use internet search or official documentation before coding.

Rules:
- Prefer official documentation.
- For LangChain, LangGraph, aiogram, FastAPI, SQLAlchemy, Alembic, Pydantic, uv, pytest, and pgvector, check current official docs when unsure.
- Do not guess API usage.
- Do not use outdated examples from memory.
- If research changes the implementation approach, mention it in HANDOFF.md.
- If internet access is unavailable, write a "Decision Required" section instead of guessing.

## Atomic Task Rule

A task must be small enough that a model can finish it without relying on long context.

Good task:

```text
Implement AgentRequest and AgentResult dataclasses only.
```

Bad task:

```text
Implement Memory Manager.
```

## Allowed Files Rule

Every task must list:

```text
Files allowed:
- ...

Files forbidden:
- ...
```

The model must not modify forbidden files.

If another file must be changed, the model must add a short reason to the handoff.

## Handoff Rule

At the end of every task, update:

```text
sprints/<sprint>/STATUS.md
sprints/<sprint>/HANDOFF.md
```

If the task changes design decisions, update:

```text
docs/DECISIONS.md
```

## Token Exhaustion Rule

If token budget is running low, stop coding and update the handoff first.

Minimum handoff:

```text
Completed:
- ...

Changed files:
- ...

Tests run:
- ...

Tests not run:
- ...

Current issue:
- ...

Next exact step:
- ...
```

## No Hidden Decisions

A model must not make product or architecture decisions silently.

Use this format:

```markdown
## Decision Required

### Question
...

### Options
A. ...
B. ...

### Recommendation
...

### Reason
...
```

## Model-Specific Usage

### GLM 5.2 High / Max

Use for:

- initial architecture skeleton;
- large refactors;
- clean module creation;
- code generation from clear specs.

Do not use for:

- vague product decisions;
- unbounded exploration.

### ChatGPT 5.5 Codex

Use for:

- precise implementation;
- debugging;
- tests;
- repository-aware edits;
- careful refactors.

Because Plus token limits may be reached quickly, use smaller tasks.

### Gemini Pro / Claude Sonnet In Antigravity

Use for:

- reviewing code structure;
- catching inconsistencies;
- writing tests;
- reasoning about context switching bugs.

### Flash Models

Use only for:

- summaries;
- file cleanup;
- simple doc updates;
- low-risk edits.

Do not use Flash for critical DB writes, memory logic, or context resolver logic.
