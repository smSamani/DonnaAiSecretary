# Codex Start Prompt

```text
Continue JobHuntingAiSecretary V3 from Markdown control files, not chat history.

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

Inspect:
- git status
- git diff --stat
- git diff

Implement only the current task.
Keep changes minimal and testable.
Do not modify forbidden files.
Do not redesign.
Do not add V1 fallback.
Do not add secrets.

Run the acceptance checks from the task.
Update STATUS and HANDOFF before stopping.
```
