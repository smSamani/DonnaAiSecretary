# Model Independence Summary

This updated pack is designed to avoid problems when switching between models.

## Why It Works

Every model has to read the same small control files and the current task file.

Each task is atomic and has:

- objective;
- allowed files;
- forbidden files;
- acceptance criteria;
- tests;
- handoff requirement.

## If A Model Runs Out Of Tokens

The next model reads:

```text
sprints/CURRENT_TASK.md
current sprint STATUS.md
current sprint HANDOFF.md
git diff
```

Then it continues.

## Important

The chat is not the project memory.

The Markdown files and repository are the project memory.
