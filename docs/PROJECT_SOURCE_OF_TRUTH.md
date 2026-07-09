# Project Source Of Truth — JobHuntingAiSecretary V3

## Product

JobHuntingAiSecretary V3 is a Telegram-first AI assistant for managing job applications, follow-ups, reminders, contacts, interview notes, and application memory.

It should behave like a personal job-hunting secretary:

```text
Telegram User
→ Telegram Transport Layer
→ JobHunter Agent
→ Memory Manager
→ Intent Router
→ Tool Registry
→ LangGraph Workflow
→ Human Verification / Interrupts
→ Safe Tool Execution
→ Business DB / Semantic Memory / Action History
→ Presentation Layer
→ Telegram Response
```

## Clean V3 Direction

Build a new clean project or clean V3 branch from scratch.

Do not keep V1 in the runtime architecture, not even as rollback.

Useful old code may be transplanted only when converted into clean V3 modules.

## Core Features For Beta

V3 beta includes only:

1. Telegram text input.
2. JobHunter Agent.
3. Memory Manager.
4. Read application memory.
5. Save application note.
6. Create reminder.
7. Mark reminder done.
8. PostgreSQL business DB.
9. Semantic chunks schema ready.
10. LangGraph checkpoints / interrupts.
11. Clean Telegram cards / buttons.
12. Debug scripts and tests.

Later:

- voice;
- documents;
- calendar;
- email;
- dashboard;
- advanced analytics.

## Critical Context Rule

```text
If the current message clearly names a company, that company is the target.
Active context is only fallback when the current message does not name a different company.
```

Example:

```text
Active context = Steel Door
Current message = Company: Driving Test Success Limited
Expected target = Driving Test Success Limited
```

Never silently attach a new explicitly named company to an old active company.

## User-Facing Bot Language

Telegram bot output should be English by default, even if the user writes in Persian/Finglish.

Internal docs and code comments can be English only.

## Acceptance For V3 Beta

V3 beta is acceptable only when:

- no V1 runtime path exists;
- Telegram handlers are transport-only;
- Agent owns routing/tool selection;
- Memory Manager exists and is tested;
- explicit company beats active context;
- save-note context switch bug is impossible by tests;
- reminder creation works with explicit and missing time;
- buttons work;
- reply context works;
- DB writes are idempotent;
- user-facing output is clean English;
- secret scan passes;
- core debug scripts pass.
