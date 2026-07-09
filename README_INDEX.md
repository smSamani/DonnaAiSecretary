# Ai Secretary V3 — Model-Independent Control Pack

This folder is designed so work can continue across different coding assistants and models without relying on chat history.

Project local path:

```text
/Users/soroushsamani/Desktop/Github Projects/Ai Secretary
```

## Read Order For Any New Model

Every new model/session must read these files first:

```text
00_START_HERE.md
docs/PROJECT_SOURCE_OF_TRUTH.md
docs/ARCHITECTURE_LOCK.md
docs/MODEL_INDEPENDENCE_PROTOCOL.md
docs/IMPLEMENTATION_RULES.md
sprints/CURRENT_SPRINT.md
sprints/CURRENT_TASK.md
```

Then inspect:

```bash
git status
git diff --stat
git diff
```

## Main Rule

Do not use chat history as source of truth.

The source of truth is:

1. Markdown control files in this pack
2. Current repository files
3. Git diff
4. Tests
5. User’s latest instruction

## Folder Map

```text
docs/
  Permanent project rules, architecture, token strategy, decisions, backlog.

sprints/
  Current sprint pointer and sprint folders.

templates/
  Reusable templates for tasks, handoff, status, decisions.

prompts/
  Prompts for Codex, GLM, Antigravity, ZCode, Claude, Gemini.

checklists/
  Acceptance checklists before marking tasks done.
```
