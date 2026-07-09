# Emergency Switch Prompt

Use when a model stopped because token limit was reached.

```text
Another model stopped mid-task because of token limits.

Do not rely on chat history.

Read:
- README_INDEX.md
- 00_START_HERE.md
- docs/PROJECT_SOURCE_OF_TRUTH.md
- docs/ARCHITECTURE_LOCK.md
- docs/MODEL_INDEPENDENCE_PROTOCOL.md
- docs/IMPLEMENTATION_RULES.md
- sprints/CURRENT_SPRINT.md
- sprints/CURRENT_TASK.md
- current sprint STATUS.md
- current sprint HANDOFF.md

Then inspect:
- git status
- git diff --stat
- git diff

Figure out what was completed from files and diff.
Continue only the current task.
Do not redesign architecture.
Do not expand scope.
Before stopping, update STATUS.md and HANDOFF.md.
```
