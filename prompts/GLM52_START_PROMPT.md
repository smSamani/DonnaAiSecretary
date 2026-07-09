# GLM 5.2 Start Prompt

Use this when starting work with GLM 5.2 High or Max.

```text
You are working on JobHuntingAiSecretary V3 / Ai Secretary.

Do not rely on chat history.

First read:
- README_INDEX.md
- 00_START_HERE.md
- docs/PROJECT_SOURCE_OF_TRUTH.md
- docs/ARCHITECTURE_LOCK.md
- docs/MODEL_INDEPENDENCE_PROTOCOL.md
- docs/IMPLEMENTATION_RULES.md
- sprints/CURRENT_SPRINT.md
- sprints/CURRENT_TASK.md

Then inspect:
- git status
- git diff --stat
- git diff

Implement only the current task.
Do not redesign architecture.
Do not add V1 fallback.
Do not put business logic in Telegram handlers.
Do not implement future features.

Before stopping:
- run required tests/checks
- update sprint STATUS.md
- update sprint HANDOFF.md
- update docs/DECISIONS.md if you made a durable decision
```
