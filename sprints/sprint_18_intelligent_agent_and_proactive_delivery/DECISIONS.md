# Sprint 18 — Decisions

## D-18-001: Replace the one-shot router with a bounded tool-calling agent

**Date:** 2026-07-09

**Context:** v1 `ARCHITECTURE_LOCK.md` mandated a one-shot router ("no ReAct", "planner cannot execute tools", one action per message). An audit proved this cannot satisfy the product: it cannot chain extract→save→remind, cannot read a case then update it, and cannot weave tools into conversation. The user explicitly requested ChatGPT-like tool-using conversation.

**Decision:** Adopt a **bounded** tool-calling agent (LangChain/LangGraph). The LLM may call allowlisted tools in a loop, but:
- the loop is hard-capped (`DONNA_MAX_AGENT_ITERATIONS`, default 4);
- only allowlisted tools may be called (no dynamic tool invention, no arbitrary code);
- every create/update/close/delete/send goes through a human-approval interrupt with scenario buttons;
- the LLM never writes the DB directly — it only emits tool calls executed by the tool_execution node with request-scoped sessions and idempotency keys.

**Why safe:** This keeps every guarantee v1 cared about (approval before writes, idempotency, allowlist, transport-only, one poller, no secrets) while removing the one-action limitation that blocked the product. "No ReAct" is replaced by "bounded tool-calling loop."

**Consequences:** `ARCHITECTURE_LOCK.md` updated to v2. `DonnaPlanner` is retained only as a deterministic fallback when the LLM is unavailable. Rollout is behind a flag with a rollback to the current router path.

## D-18-002: Proactive delivery is a background worker, not a poller

**Date:** 2026-07-09

**Decision:** Add a single background delivery worker (asyncio task in the same process by default; may be a separate scheduled process later) that queries due reminders and pushes Telegram messages using the existing Bot instance. It writes only delivery state (`delivered_at` / `notified`). It never starts a second update poller.

**Why:** Proactive reminders require the app to act without an incoming message. The one-poller rule is preserved because sending ≠ polling.

## D-18-003: Delete vs. close semantics

**Date:** 2026-07-09

**Decision:** "Close a case" sets `Job.status = closed` (reversible, keeps history). "Delete a case" performs a hard delete of the Job and its children **only on explicit user request with approval**; default UI offers Close first. Reminder "delete" maps to the existing soft `cancel` plus an optional hard delete tool, both approval-gated where destructive.

**Why:** Preserve auditability by default; allow true deletion when the user insists, but never without approval.

## D-18-004: Extraction and case resolution are separate, reusable services

**Date:** 2026-07-09

**Decision:** `app/ai/extraction.py` becomes a real structured-output LLM service returning `ApplicationExtraction`. `app/ai/case_resolver.py` is a new service that maps a message to an existing Job via explicit → reply → active → alias → semantic (pgvector) → LLM disambiguation. Both are pure (no DB writes) and are called by tools/nodes, so they are testable in isolation and reusable by both the agent and the (retained) router fallback.
