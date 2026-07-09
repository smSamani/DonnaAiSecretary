# Implementation Rules

## Runtime Rules

- No V1 in runtime architecture.
- No legacy fallback paths.
- No old deterministic write routes.
- No business logic inside Telegram handlers.
- No direct DB writes from Agent except through tools/repositories.
- No unbounded autonomous ReAct loop.
- No Deep Agents.
- No sandboxes.
- No secrets in code, docs, logs, or tests.

## Agent Rules

The JobHunterAgent must:

1. Normalize AgentRequest.
2. Load memory snapshot.
3. Classify intent.
4. Resolve context.
5. Select registered tool/workflow.
6. Run or resume LangGraph workflow.
7. Return AgentResult.

The Agent must not:

- format Telegram-specific messages directly;
- manipulate Telegram objects;
- commit DB writes without safe tools;
- invent unregistered tools.

## Memory Rules

Context priority:

1. Explicit current message fields.
2. Telegram reply context.
3. Active workflow interrupt state.
4. Recent conversation timeline.
5. Working memory active context.
6. Business DB matching.
7. Semantic retrieval.
8. Ask user.

Critical:

```text
Working memory helps only when the user is implicit.
Working memory must never override explicit user text.
```

## Write Safety Rules

For writes:

- validate target;
- use idempotency key;
- record action history;
- write raw input when useful;
- record timeline event;
- return clean result;
- avoid duplicate writes.

Risky writes require confirmation.

Destructive actions require confirmation.

## Presentation Rules

User-facing Telegram output must be:

- clean;
- English by default;
- concise;
- no debug labels;
- no graph node names;
- no raw SQL;
- no stack traces;
- no checkpoint payloads;
- no internal reasoning.

## Testing Rules

Every core behavior must have tests.

Critical tests:

- explicit company beats active context;
- save note with new company does not attach to old company;
- missing reminder time triggers interrupt;
- confirm reminder creates one reminder only;
- repeated callback is idempotent;
- mark done targets replied/callback reminder;
- Telegram transport does not own business logic.
