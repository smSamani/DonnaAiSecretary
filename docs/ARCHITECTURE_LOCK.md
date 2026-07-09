# Architecture Lock (v2 — 2026-07-09)

This file prevents models from redesigning the project every time context changes.

**v2 change note:** v1 locked Donna as a one-shot "router" — one message classified into exactly one action, planner forbidden from calling tools, "no ReAct". That design cannot satisfy the product: intelligent applicant tracking, follow-up updates that find the right case, auto-reminders, proactive scheduled delivery, delete/close, and natural tool-using conversation. v2 replaces the one-shot router with a **bounded tool-calling agent** plus a **proactive delivery worker**, while keeping every safety guarantee that mattered (transport-only handlers, allowlisted tools, human approval before writes, idempotency, one poller, no secrets). The rationale is recorded in `sprints/sprint_18_intelligent_agent_and_proactive_delivery/DECISIONS.md`.

## Locked Architecture (v2)

```mermaid
flowchart TD
    U[Telegram User] --> T[Telegram Transport Layer]
    T --> A[JobHunter Agent Adapter]

    A --> DG[DonnaGraph: Bounded Tool-Calling Agent]

    subgraph DonnaGraph
        CTX[context_retrieval: history + active case + memory snapshot]
        AGENT[agent_llm: reason + choose tool calls]
        GUARD[guardrails: input + output sanitize]
        APPROVE[approval_interrupt: human-in-the-loop before writes]
        EXEC[tool_execution: allowlisted tools only]
        OBS[observation: fold tool results back in]
        FIN[final_response: compose + stream]
        PERSIST[persistence: timeline + pending workflow + audit]
    end

    CTX --> AGENT --> GUARD
    AGENT -->|write/destructive tool| APPROVE
    APPROVE -->|approved| EXEC
    APPROVE -->|rejected| FIN
    AGENT -->|read-only tool| EXEC
    EXEC --> OBS --> AGENT
    AGENT -->|done, max_iters reached, or just chat| FIN
    FIN --> PERSIST

    EXEC --> REG[Allowlisted Tool Registry]
    REG --> SAVE[save_application / update_case]
    REG --> READ[read_memory]
    REG --> REM[create_reminder]
    REG --> ACT[reminder_action]
    REG --> CLOSE[close_case / delete_case]
    REG --> LIST[list_inventory]
    REG --> EXTRACT[extract_application_fields]

    EXEC --> DB[(PostgreSQL Business DB)]
    EXEC --> VEC[(pgvector Semantic Memory)]
    EXEC --> HIST[(Durable Action History)]
    DG --> CP[(LangGraph Checkpoints)]

    PERSIST --> P[Presentation Layer]
    P --> OUT[Clean Telegram Card / Text / Buttons]
    OUT --> T

    SCH[Proactive Delivery Worker] -->|due reminders| DB
    SCH -->|compose summary| P
    SCH -->|push message| T
```

## Locked Layers (v2)

| Layer | Responsibility | Must Not Do |
|---|---|---|
| Telegram Transport | receive/send messages, callbacks, replies, auth, timeout | business decisions, DB writes |
| JobHunter Agent Adapter | build request, invoke DonnaGraph, deliver result | own routing logic (that lives in the graph) |
| DonnaGraph agent loop | reason over history+memory, choose allowlisted tool calls, converse, stream | invent non-allowlisted tools; run an unbounded loop; write DB from the LLM directly |
| Tool Execution node | run only allowlisted tools with request-scoped sessions + idempotency | expose internals; skip approval on sensitive writes |
| Extraction service | turn raw text (JD, note, follow-up) into structured `ApplicationExtraction` | write the DB itself |
| Case Resolver | map a message to the correct existing Job via explicit/reply/active/alias/semantic | overwrite an explicitly named company |
| Approval / HITL | interrupt before create/update/close/delete/send actions with scenario buttons | auto-approve destructive actions |
| Proactive Delivery Worker | on schedule, find due reminders, compose a summary, push to Telegram, mark delivered | double-send; run a second Telegram poller; write business truth beyond delivery state |
| Business DB | durable structured state (jobs, events, contacts, reminders) | store only graph state |
| Semantic Memory (pgvector) | fuzzy recall + case resolution | replace structured DB |
| Action History | idempotency + audit for every write | user-facing copy |
| Presentation | clean cards/buttons/streamed text | expose internals |

## Bounded Agent Rules (replaces v1 "No ReAct")

The agent loop IS a tool-calling loop, but it is **bounded and safe**:

1. **Hard iteration cap.** The agent may call tools and observe results in a loop, but the loop MUST stop at `DONNA_MAX_AGENT_ITERATIONS` (default `4`). After the cap it must produce a final response or a safe clarification. No unbounded loops.
2. **Allowlist only.** The LLM may only call tools registered in the allowlisted Tool Registry. It may NOT invent tool names or execute arbitrary code. An unknown tool name is a safe no-op, never an error to the user.
3. **Approval before writes.** Any tool that creates, updates, closes, deletes, or sends MUST go through the approval interrupt (human-in-the-loop) with scenario-appropriate buttons, unless the user's current message is itself the explicit confirmation. Read-only tools (read_memory, list_inventory, extract) may run without approval.
4. **Idempotency required.** Every write tool uses a durable idempotency key (user + chat + message/callback id + action type + target). Duplicate callbacks are safe.
5. **The LLM never touches the DB directly.** It only emits structured tool calls; the tool_execution node performs the actual, audited writes with request-scoped sessions.
6. **Transport stays transport-only.** Handlers build requests, enforce auth + timeout, and deliver results. No business writes in transport.

## Proactive Delivery (new locked component)

- A single background worker (asyncio task inside the one process, or a separate scheduled process — never a second Telegram poller) periodically queries due reminders (`status = pending AND reminder_at <= now AND delivered_at IS NULL`).
- For each due reminder it composes a summary (reminder task + linked Job context if `job_id` is set) via the Presentation layer and pushes it to the user's Telegram chat.
- After a successful push it sets `delivered_at` (and/or a `notified` status) so the same reminder is never sent twice. Delivery state is the ONLY business field the worker writes.
- The worker respects the one-poller rule: it uses the same Bot instance to *send*, but does not start a second update poller.

## Streaming (new locked capability)

- DonnaGraph MAY stream partial output using LangGraph streaming (`astream` / `astream_events`).
- Telegram has no token stream, so streaming is surfaced as **progressive message edits**: send an initial placeholder, then edit it as chunks arrive, throttled to respect Telegram rate limits. Streaming is optional and behind `DONNA_STREAMING_ENABLED` (default off) until validated.

## Locked Project Structure (v2 additions in **bold**)

```text
app/
  main.py
  config.py
  logging.py
  security.py

  transport/            # transport-only
  agent/                # JobHunterAgent adapter into DonnaGraph
  graphs/
    donna_graph.py      # the bounded tool-calling agent
    checkpointing.py
    ...
  ai/
    extraction.py       # ** real structured extraction service (LLM) **
    case_resolver.py    # ** alias + semantic + LLM case resolution **
    donna_planner.py    # retained as deterministic fallback only
    llm_factory.py
  tools/                # allowlisted tools, each idempotent
    save_application_note.py
    update_case.py      # ** log follow-up events + update job fields **
    close_case.py       # ** close / archive / delete a case (approval-gated) **
    create_reminder.py
    reminder_actions.py
    read_application_memory.py
    list_inventory.py
  workers/
    reminder_delivery.py # ** proactive due-reminder delivery worker **
  memory/
  db/
  presentation/
    reminder_summary_cards.py # ** proactive reminder summary card **
```

## Redesign Restriction

Do not propose alternative architectures unless the user explicitly asks. The governing design is now this v2 lock plus `sprints/sprint_18_intelligent_agent_and_proactive_delivery/`. If a task requires changing this architecture, stop and create a `Decision Required` note (see `templates/DECISION_REQUIRED_TEMPLATE.md`).

## Invariants That Must Never Regress

- No V1 fallback.
- Telegram handlers stay transport-only.
- Exactly one Telegram update poller per bot token.
- No secrets in logs, responses, or commits.
- Every write is idempotent and audited.
- Sensitive/destructive writes require human approval.
- The agent loop is always bounded by a hard iteration cap.
- User-facing output is clean (no `missing_`, `failed_tool`, `internal_error`, tracebacks, raw callback payloads, raw SQL).
