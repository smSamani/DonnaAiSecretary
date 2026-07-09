# Sprint Roadmap — Sprint 05 To Sprint 12

This roadmap converts the remaining V3 beta backlog into executable, model-independent sprints.

The goal is to continue after Sprint 04 and complete a real V3 Beta.

## Overall Flow

```text
Sprint 05 → Database Persistence
Sprint 06 → Real Tool Integration
Sprint 07 → Real LangGraph Workflows
Sprint 08 → Telegram Integration
Sprint 09 → Presentation Layer
Sprint 10 → Testing And Hardening
Sprint 11 → Beta Integration
Sprint 12 → Release And Deployment
```

## Sprint 05 — Database Persistence

Purpose:

```text
Make PostgreSQL the durable business source of truth.
```

Includes:

- SQLAlchemy models;
- Alembic migrations;
- async DB sessions;
- repository layer;
- idempotency and action history;
- DB smoke tests.

## Sprint 06 — Real Tool Integration

Purpose:

```text
Connect tools to real repositories, memory, and action history.
```

Includes:

- read memory tool;
- save application note tool;
- create reminder tool;
- reminder action tool;
- list inventory tools;
- integration tests.

## Sprint 07 — Real LangGraph Workflows

Purpose:

```text
Replace skeleton/simulated workflow behavior with real LangGraph workflows.
```

Includes:

- base graph state;
- workflow runner;
- checkpoint support;
- save note graph;
- reminder graph;
- reminder action graph;
- read memory graph;
- interrupt/resume tests.

## Sprint 08 — Telegram Integration

Purpose:

```text
Connect Telegram for real while keeping Telegram handlers transport-only.
```

Includes:

- aiogram app startup;
- auth guard;
- transport-only handlers;
- callbacks;
- reply context capture;
- delivery and cleanup;
- network resilience;
- integration tests.

## Sprint 09 — Presentation Layer

Purpose:

```text
Create clean Telegram-ready output cards and safe buttons.
```

Includes:

- card payload contract;
- note cards;
- reminder cards;
- action cards;
- answer cards;
- clarification/error cards;
- presentation tests.

## Sprint 10 — Testing And Hardening

Purpose:

```text
Make dangerous bugs hard or impossible.
```

Includes:

- context switch test suite;
- idempotency test suite;
- secret scan;
- logging/error handling;
- dependency/version checks;
- run-all debug checks.

## Sprint 11 — Beta Integration

Purpose:

```text
Prove the system works end-to-end for core beta flows.
```

Includes:

- save note E2E;
- read memory E2E;
- reminder create E2E;
- mark done E2E;
- reply context E2E;
- beta acceptance review.

## Sprint 12 — Release And Deployment

Purpose:

```text
Prepare V3 Beta to run and be maintained safely.
```

Includes:

- runtime configuration review;
- health checks;
- local runbook;
- production runbook;
- backup/recovery notes;
- beta release tag/checklist.

## Non-Negotiable Rules Across All Sprints

- No V1 fallback.
- No hidden legacy orchestration.
- Telegram handlers remain transport-only.
- JobHunterAgent owns routing and tool selection.
- Memory is first-class.
- Explicit company beats active company.
- PostgreSQL is business source of truth.
- LangGraph checkpoints are workflow state only.
- DB writes happen through safe tools/repositories.
- User-facing output is clean English.
- No secrets in repo.
- No raw stack traces or internals in Telegram.
