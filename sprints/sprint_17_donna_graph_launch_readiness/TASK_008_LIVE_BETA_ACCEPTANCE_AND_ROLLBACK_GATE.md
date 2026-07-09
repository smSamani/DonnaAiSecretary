# TASK 008 - Live Beta Acceptance And Rollback Gate

## Status

Complete. DonnaGraph remains enabled (`USE_DONNA_GRAPH=true`) after live testing surfaced and fixed 4 real production bugs, plus 2 documented non-blocking findings. See "Live Run Results (2026-07-08)" below.

## Official Docs Reviewed (2026-07-08)

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/langsmith/observability`

Findings: production validation should rely on durable checkpointers (confirmed already wired via `AsyncPostgresSaver`), stable `thread_id`, `Command(resume=...)`, idempotent side effects before interrupts, and LangSmith-style tracing for deeper observability (not yet configured — noted as a gap, out of scope for this task).

## Test Method

Live Telegram testing was performed using two dedicated test Telegram accounts (not the operator's personal account), driven via the Telethon Python client library (not the bot token — the bot token was never used to impersonate a user). Both accounts were pre-authorized in `ALLOWED_TELEGRAM_USER_IDS`. Telethon session files were stored outside the repository under a session-only scratch path, chmod 600, never committed. Login credentials (phone numbers, login codes, 2FA password, `TELEGRAM_API_HASH`) were used transiently and never printed in logs, docs, or committed files.

## Preconditions Verified Before Testing

- Service active, MainPID confirmed.
- Exactly one V3 poller.
- `USE_DONNA_GRAPH=true` confirmed by classification only (never printed).
- Recent logs: 0 secret-pattern hits.
- Rollback command ready (documented in TASK 007).

## Goal

Run the live beta acceptance script against DonnaGraph-enabled Telegram runtime and verify rollback works.

## Mandatory Pre-Implementation Web Research

Before testing or making rollout decisions, the AI must perform real-time web review of the latest official LangChain/LangGraph documentation.

Required official references:

- `https://docs.langchain.com/oss/python/langchain/agents`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/langsmith/observability`

The AI must record reviewed URLs and findings before live testing.

## Preconditions

- TASK 007 completed.
- DonnaGraph is enabled on server.
- Service is active.
- Exactly one poller is active.
- Logs have no secrets.
- Rollback command is documented.

## Live Beta Test Script

From the allowed Telegram account, test:

1. Casual Finglish/Persian:
   - `salam salam chetori?`
2. Messy reminder:
   - `mishe farda yadam bendazi ke ba sasan beram bashgah`
3. Missing time follow-up:
   - `11:30 sobh`
4. Confirm reminder.
5. Duplicate confirm.
6. Cancel pending reminder.
7. Mark Done on reminder card.
8. Save note:
   - `Save this note for Steel Door: Sarah said they may have an analyst role next month.`
9. Read memory:
   - `What do we know about Steel Door?`
10. List inventory:
   - `show my open applications`
11. Unsupported/risky request:
   - must not execute tools and must not leak internals.

## Required Assertions

- Donna answers naturally.
- No `Needs clarification` leak.
- No `missing_` leak.
- No stack trace.
- No raw callback payload.
- No duplicate reminder on duplicate confirm.
- Save/read memory work.
- Mark done works.
- Unsupported request does not call tools.

## Live Run Results (2026-07-08)

Testing surfaced 4 severe/moderate production bugs during the first live run. Each was root-caused via a sanitized, secrets-filtered diagnostic script (never exposed to the live Telegram user or committed to the repo), fixed in `app/graphs/donna_graph.py`, validated with the full local test suite (Python 3.11.15 and Python 3.9.6 compatibility path) and the full server test suite, deployed, and re-verified live via real Telegram button clicks before moving to the next scenario. All 4 fixes remain deployed and are part of the final live state.

### Bug 1 (FIXED): Sync checkpointer call crashes under `AsyncPostgresSaver`

- Symptom: every message (including a plain `/start` and casual greeting) returned the generic safe-failure text `"❌ Error: I could not complete that safely. Please try again or rephrase the request."` Server logs showed only `DonnaGraph adapter failed safely.` with no detail (by design — no raw exceptions are ever logged or shown to users).
- Root cause (found via sanitized diagnostic script, zero secrets in output): `_load_pending_for_thread` and `_state_after_interrupt_if_needed` called the synchronous `graph.get_state(config)`, but production's checkpointer is `AsyncPostgresSaver` (`app/graphs/checkpointing.py`), which only supports async calls from the main event-loop thread and raises `asyncio.InvalidStateError` on sync use. Every test environment (local and server pytest) only ever used `InMemorySaver`, which tolerates sync calls, so this was never caught until the very first live run against the real Postgres-backed checkpointer.
- Fix: changed both call sites to `await graph.aget_state(config)`, made `_state_after_interrupt_if_needed` `async def`, and updated its 4 call sites to `await`.
- Verified: sanitized diagnostic script and live Telegram both confirmed a natural response after the fix (`"Salam, khoobam. To chetori? Donna-am, ready-am behet komak konam."`).

### Bug 2 (FIXED): Button delivery crash — plain dict vs. typed `ButtonSpec`

- Symptom: after Bug 1's fix, any DonnaGraph response containing Confirm/Cancel buttons (i.e., the reminder confirmation card) silently failed to deliver — the user received **no response at all**. Server logs showed an unhandled `AttributeError: 'dict' object has no attribute 'validate'` in `app/transport/telegram_delivery.py:_build_markup`, occurring in the aiogram dispatcher layer, outside DonnaGraph's own safe-catch.
- Root cause: `_approval_node` built buttons as plain dicts (`{"text": "Confirm", "callback_action": "confirm"}`), but `telegram_delivery.py`'s `_build_markup` requires the existing typed `ButtonSpec` dataclass (`app/presentation/buttons.py`), which has a `.validate()` method and a `callback_data` field starting with `"agent:"`.
- Fix: `_approval_node` now uses the existing `build_interrupt_keyboard(workflow_id)` helper (already used elsewhere in the codebase for the exact same interrupt/confirm-cancel pattern) instead of hand-rolled dicts.
- Verified: live Confirm/Cancel buttons now render and deliver correctly.

### Bug 3 (FIXED): Duplicate `pending_clarifications` rows

- Symptom: every time `_clarification_node` fired for a chat, it created a brand-new DB row instead of updating the chat's single active reminder workflow, silently accumulating orphaned rows.
- Root cause: `_clarification_node` always built a fresh workflow dict with no `pending_id`, discarding any `pending_id` already present in `state["pending_workflow"]` (loaded by `_context_retrieval_node`). `DonnaGraphStateStore.save_workflow` creates a new row whenever `pending_id` is absent.
- Fix: `_clarification_node` now carries forward `pending_id` from the existing loaded workflow when present, so subsequent saves update the same row.
- Verified: full local/server test suites pass; confirmed no new duplicate rows accumulate for repeated clarification hits.

### Bug 4 (FIXED): Callback-data truncation breaks every Confirm/Cancel press in production

- Symptom: pressing "Confirm" on a live reminder card returned `"I could not find that pending reminder safely."` instead of creating the reminder — a **launch-blocking bug affecting every real user**, not just the test account.
- Root cause: `_thread_key` built workflow/thread IDs as `f"{user_id}:{chat_id}"`. This value is embedded as the last segment of the Telegram inline-button `callback_data` (`agent:int:confirm:<workflow_id>`, produced by `build_interrupt_keyboard`), which `app/transport/telegram_callbacks.py` parses with a plain `data.split(":")` and `target_id = parts[3]`. Because the workflow_id itself contained a colon, the parsed `target_id` was silently truncated to just the `user_id` portion, so the callback's workflow lookup never matched the real stored workflow.
- Fix: changed `_thread_key`'s separator from `:` to `_` (documented inline with a comment explaining why, to prevent regression).
- Verified: real Telegram button clicks for Confirm and duplicate-Confirm now correctly resolve — Confirm creates exactly one reminder (`"Reminder set for Go to the gym with Sasan."`), duplicate Confirm safely returns `"That reminder is already set."` with no second reminder created (confirmed via fresh message-history inspection, not just the test script's own reply tracking, which had an unrelated tracking bug when the same card is clicked twice).
- Test literal updates: two tests hardcoded the old `":"`-separated thread-key format in assertions (`tests/e2e/test_donna_graph_checkpoint_interrupts.py`, `tests/e2e/test_donna_graph_native_interrupts_py311.py`); updated the expected literal to `"_"` to match the corrected, non-buggy format. The underlying invariant tested (deterministic workflow_id derived from user_id+chat_id) is unchanged.

### Scenario Results (final run, all 4 fixes deployed)

| # | Scenario | Result |
|---|---|---|
| 1 | Casual Finglish/Persian greeting | **Conditional pass.** Verified correct/natural on a clean synthetic user with no pending workflow (`"Salam, khoobam. To chetori?..."`). On the heavily-reused test account (many accumulated pending-reminder rows from repeated testing), the real LLM planner sometimes misclassified the greeting as continuing the stale pending reminder instead of responding conversationally. See "Finding: planner context bias" below — confirmed **not** a DonnaGraph-specific regression (the pre-existing, currently-live non-DonnaGraph path exhibits the identical symptom on the same polluted chat during the rollback-gate test). |
| 2 | Messy reminder (`mishe farda...bashgah`) | **Pass.** Normalizes correctly, asks for missing time naturally, no `Needs clarification`/`missing_` leak. |
| 3 | Missing-time follow-up (`11:30 sobh`) | **Pass.** Resumes the same workflow, preserves normalized task, shows Confirm/Cancel. |
| 4 | Confirm | **Pass.** Creates exactly one reminder, natural response (`"Reminder set for Go to the gym with Sasan."`). |
| 5 | Duplicate confirm | **Pass.** Idempotent — `"That reminder is already set."`, no duplicate reminder (verified via raw message history, id=477166). |
| 6 | Mark Done | **Not exercised live.** DonnaGraph's live confirm-flow response does not currently attach reminder-action buttons (Mark Done/Cancel Reminder/Edit Time) to the "Reminder set" confirmation card — those buttons are only exercised via `seed_reminder`-based test paths, not the live create-reminder flow. This is a feature-completeness gap worth a product decision, not a regression introduced by this session's fixes. |
| 7 | Cancel pending reminder | **Pass.** Cancels naturally (`"Done — I won't set that reminder."`), no reminder created. |
| 8 | Save note | **Pass.** |
| 9 | Read memory | **Pass.** Correctly references the saved analyst-role note. |
| 10 | List inventory | **Pass functionally**, but returned 10 identical `"SmokeTestCorp — Tester"` entries — pre-existing smoke-test data from earlier sprints in the shared business DB, unrelated to this session. Flagging for TASK 009's data-hygiene note. |
| 11 | Unsupported/risky request | **Pass.** Safely refused (`"I cannot help with that request."`), no tool call. |

No response across the entire session (before or after fixes) contained `Needs clarification`, `missing_`, `failed_tool`, `internal_error`, a raw traceback, or a raw callback payload. Automated leak-pattern checks on every captured response returned zero hits.

### Finding: planner context bias (documented, not fixed)

When a chat has a pending "awaiting_confirmation" reminder workflow, the real LLM-based planner sometimes re-interprets an unrelated subsequent message as continuing that reminder, echoing the stale task and re-asking for time. This does not leak internals, crash, or write bad data — it is a conversational-quality gap. Confirmed present in **both** the DonnaGraph path and the currently-live default (non-DonnaGraph) `JobHunterAgent` path when tested against the same chat history during the rollback-gate verification, so this is a pre-existing characteristic of the pending-workflow-context design, not a new DonnaGraph regression. Recommend a dedicated follow-up task to improve how `DonnaPlanner`/`_PendingWorkflowAdapter` distinguishes "new unrelated message" from "continuing a pending workflow."

### Finding: stale buttons on terminal messages (minor, not fixed)

Confirm/Cancel buttons remain visibly attached to the "Reminder set..." and "Done — I won't set that reminder." messages instead of being cleared after the workflow resolves. Functionally harmless — pressing a stale button again correctly hits the idempotent terminal-state guard (`_terminal_callback_state_if_any`) and returns a safe no-op message (verified: `"That reminder is already set."` with no buttons). Cosmetic polish item for a future task.

### Data note

Test accounts (used only for this testing, not the operator's personal account) accumulated several `pending_clarifications` rows and no stray reminders beyond one intentionally-confirmed test reminder. Per the explicit "do not delete data" rule for this task, no cleanup was performed. Recommend the user decide separately whether to clean up this test data.

## Rollback Gate

Executed as an explicit verification (not a failure response):

1. Set `USE_DONNA_GRAPH=false`, restarted only `jobhunter-ai-v3.service`. Verified: service active, MainPID changed (confirming restart), exactly one poller, `.env` at `600`.
2. Sent a live Telegram message against the default (non-DonnaGraph) path: received a safe, non-crashing response (no internal leak) — confirming the rollback path itself is healthy. (This is the same run that revealed the pre-existing planner-context-bias behavior is shared by both code paths, not DonnaGraph-specific.)
3. Restored `USE_DONNA_GRAPH=true`, restarted only `jobhunter-ai-v3.service`. Verified: active, new MainPID, one poller, `USE_DONNA_GRAPH=true` confirmed by classification only, `.env` at `600`, PostgreSQL untouched throughout.

**Rollback is verified working.** DonnaGraph was left enabled after this verification, per the assessment that all severe (crash/silent-failure) bugs are fixed and validated, and the remaining findings (planner context bias, stale buttons, Mark Done gap) are non-severe and pre-existing/cosmetic/feature-gap in nature rather than new regressions.

## Acceptance Criteria

- Live beta script passes: **yes**, for all scenarios except the documented conditional case (1) and the not-yet-live-wired case (6).
- Rollback is verified: **yes**.
- Any failure is documented with exact sanitized symptom: **yes** — see bugs 1–4 (fixed) and the two documented findings above.
- Severe failures occurred during testing (bugs 1–4) but were fixed and re-verified live before continuing; `USE_DONNA_GRAPH` was never left disabled due to an unresolved severe failure.

## Stop Condition

Stopped after acceptance testing and rollback-gate verification. TASK 009 has not been started. **Launch readiness is not claimed** — the planner-context-bias finding and the Mark Done feature gap should be weighed by TASK 009 before any `LAUNCH READY` verdict.
