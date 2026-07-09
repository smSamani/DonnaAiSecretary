# Model And Token Strategy

## Goal

Avoid losing progress when one app/model reaches token limits.

## Strategy

Use:

```text
Small atomic tasks
+ status files
+ handoff files
+ git diff
+ tests
```

Do not use one huge chat as project memory.

## Recommended Model Usage

| Work Type | Preferred Model |
|---|---|
| Clean architecture skeleton | GLM 5.2 High / Max |
| Precise repo edits | Codex high / medium |
| Test writing | Codex / Claude Sonnet |
| Code review | Claude Sonnet / Gemini Pro |
| Large summarization | Gemini Flash / fast models |
| Critical memory/context logic | highest available model |
| DB migration and idempotency | highest available model |
| Telegram UX polish | medium/high model |

## Token Saving Rules

1. Never paste the whole project into a model.
2. Give only the current task file plus relevant source files.
3. Ask the model to inspect code, not redesign.
4. Do not ask for multiple phases in one prompt.
5. Keep each task under one focused outcome.
6. Use git diff as handoff, not chat history.
7. Update Markdown state after every task.

## When Switching Models

New model reads:

```text
README_INDEX.md
00_START_HERE.md
docs/PROJECT_SOURCE_OF_TRUTH.md
docs/ARCHITECTURE_LOCK.md
docs/MODEL_INDEPENDENCE_PROTOCOL.md
sprints/CURRENT_SPRINT.md
sprints/CURRENT_TASK.md
sprints/<current_sprint>/STATUS.md
sprints/<current_sprint>/HANDOFF.md
```

Then:

```bash
git status
git diff --stat
git diff
```

## Emergency Switch Prompt

Use this when a model stopped mid-task:

```text
You are continuing JobHuntingAiSecretary V3 after another model stopped because of token limits.

Do not rely on chat history.

Read:
- README_INDEX.md
- 00_START_HERE.md
- docs/PROJECT_SOURCE_OF_TRUTH.md
- docs/ARCHITECTURE_LOCK.md
- docs/MODEL_INDEPENDENCE_PROTOCOL.md
- sprints/CURRENT_SPRINT.md
- sprints/CURRENT_TASK.md
- current sprint STATUS.md
- current sprint HANDOFF.md

Then inspect:
- git status
- git diff --stat
- git diff

Continue only the current task.
Do not redesign architecture.
Before stopping, update STATUS.md and HANDOFF.md.
```
