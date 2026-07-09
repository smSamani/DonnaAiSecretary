# Start Here — Mandatory Instructions For Any Coding Model

You are working on **JobHuntingAiSecretary V3 / Ai Secretary**.

This is a clean V3 build.

## Non-Negotiable Rules

- No V1 fallback.
- No hidden legacy orchestration.
- Telegram handlers must stay transport-only.
- The JobHunter Agent owns routing and tool selection.
- Memory is a core product feature.
- LangGraph is used for stateful workflows, interrupts, resume, and checkpoints.
- PostgreSQL is the structured business source of truth.
- pgvector / semantic chunks are used for semantic memory.
- Current explicit user text beats old active context.
- Explicit company beats active company.
- Writes must be safe and idempotent.
- Do not commit secrets.
- Do not expose internal reasoning, raw SQL, stack traces, checkpoint payloads, or debug labels to the Telegram user.

## How To Continue Work

1. Read `README_INDEX.md`.
2. Read `docs/PROJECT_SOURCE_OF_TRUTH.md`.
3. Read `docs/ARCHITECTURE_LOCK.md`.
4. Read `docs/MODEL_INDEPENDENCE_PROTOCOL.md`.
5. Read `sprints/CURRENT_SPRINT.md`.
6. Read `sprints/CURRENT_TASK.md`.
7. Inspect repository state with:
   ```bash
   git status
   git diff --stat
   git diff
   ```
8. Only perform the current task.
9. Do not expand scope.
10. Update the relevant `STATUS.md`, `HANDOFF.md`, and `DECISIONS.md` files before stopping.

## If Context Is Missing

Do not guess. Write a short `Decision Required` section in the relevant task or handoff file.

## If Token Is Running Out

Before stopping, update:

```text
sprints/CURRENT_TASK.md
sprints/<current_sprint>/STATUS.md
sprints/<current_sprint>/HANDOFF.md
```

Include:

- completed files;
- changed files;
- tests run;
- tests not run;
- next exact step;
- blockers;
- known risks.
