# Codex Prompt — Sprint 18, TASK 006 then TASK 007

> Paste everything below the line into Codex. Ground-truth verified against the repo on 2026-07-09.
> TASK 001–005 are DONE and merged. **Do these two tasks SEQUENTIALLY: finish 006, run its tests,
> then start 007.** Both edit `app/graphs/donna_agent.py`, so doing them in parallel would collide.
> The reviewer checks each against its acceptance list.

---

You are implementing **TASK 006** and then **TASK 007** of Sprint 18 in the `Ai Secretary`
(JobHuntingAiSecretary V3 / "Donna") project. TASK 005 shipped a bounded tool-calling agent
(`app/graphs/donna_agent.py`, `app/graphs/agent_tools.py`) behind `USE_DONNA_AGENT`, with approval
before every write. 006 and 007 build on it. Stack: LangChain + LangGraph + SQLAlchemy async +
Postgres/pgvector; Gemini LLM. Python 3.11 prod / 3.9 local. **Read the installed-version LangGraph /
aiogram docs in `REFERENCES.md` before coding — do not code from memory; record what you used.**

## Mandatory reading (before either task)

1. `docs/ARCHITECTURE_LOCK.md` v2, `sprints/sprint_18_.../GOAL.md`, `REFERENCES.md`, `HANDOFF.md`
   (has the TASK 003/004/005 shapes), `TASK_006_AUTO_REMINDER_SUGGESTION.md`, `TASK_007_STREAMING_RESPONSES.md`.
2. `app/graphs/donna_agent.py` — the agent graph: `DONNA_AGENT_SYSTEM_PROMPT`, `_agent_node`,
   `_route_after_agent`, `_approval_prepare_node`, `_tool_execution_node`, `_final_response_node`,
   `DonnaAgentResult`, `_result_from_state`.
3. `app/graphs/agent_tools.py` — the tool registry (`AgentToolSpec`, `TOOL_SPECS`, `AgentToolExecutor`)
   and the `create_reminder` wrapper.
4. `app/tools/create_reminder.py` — `CreateReminderTool` (see Frozen Facts below).
5. `app/transport/telegram_delivery.py` (`deliver`, `_format_card`, `_build_markup`) and
   `app/transport/telegram_handlers.py` (how a turn is delivered) — for 007.

## ⚠️ Frozen Facts (already done — do NOT redo or re-add)

- **Config flags already exist** in `app/config.py`: `config.auto_reminder_suggestions_enabled`
  (env `AUTO_REMINDER_SUGGESTIONS_ENABLED`, default true) and `config.donna_streaming_enabled`
  (env `DONNA_STREAMING_ENABLED`, default false). **READ them. Do NOT edit `app/config.py`.**
- **`CreateReminderTool` already persists everything the worker needs**: it sets `job_id` (from
  `CreateReminderInput.target_job_id` or `target_company_hint`), and stores
  `metadata_json={"user_id","chat_id"}`, `source_message_id`, `source_summary` on the `Reminder`.
  So TASK 006 requirement "persist link + delivery routing" is ALREADY satisfied — **do not modify
  `create_reminder.py` or `repositories.py` for this**; just make the agent pass `target_job_id` and
  the time through the existing `create_reminder` tool wrapper.
- **The proactive worker (TASK 001) already delivers** due reminders with a job summary; you only need
  to make the reminder get CREATED (006). Do not touch the worker.
- **Approval + all six live-only traps are already handled in the agent** (async `aget_state`, `_`
  thread ids, `ButtonSpec` via the adapter, shared checkpointer, JSON-safe interrupt payloads, py3.11
  gating). Do not reintroduce them; reuse the existing nodes/patterns.

## Forbidden files / actions (both tasks)

- Do NOT edit: `app/config.py`, `app/db/models.py`, `app/db/repositories.py`, `app/db/migrations/*`,
  `app/tools/*` **except** you may leave `create_reminder.py` untouched (it's already correct),
  `app/ai/extraction.py|case_resolver.py|embeddings.py`, `app/main.py`, `.env`.
- Do NOT create a reminder or run any write without approval.
- Do NOT start a second Telegram poller or change auth/timeout guards (007 handler wiring sends only).
- Do NOT break the flag-off default path for either task (regression must be byte-for-byte).
- Do NOT print secrets or leak internal node names / raw tool payloads to the user.

===================================================================================
## TASK 006 — Auto-Reminder Suggestion from Content   (do this FIRST)
===================================================================================

**Goal:** when a save/update yields a future action (`extraction.next_action` +
`next_action_at_local`), the agent PROPOSES a case-linked `create_reminder` (approval card); on
approve, a `Reminder(job_id=…)` is created (metadata already handled by the tool), which the TASK 001
worker later delivers with case context.

### Allowed files (006)
```text
app/graphs/donna_agent.py                    (system prompt + surface next-action so the LLM proposes create_reminder)
app/graphs/agent_tools.py                    (only if the create_reminder wrapper needs job_id/when_local mapping)
tests/e2e/test_auto_reminder_suggestion.py   (new)
```

### Steps (006)
1. **Surface the next-action.** After a `save_application`/`update_case` tool runs, the tool result /
   observation the agent sees should include the extraction's `next_action` and `next_action_at_local`
   and the resolved `job_id`, so the LLM has what it needs to propose a follow-up reminder. If the
   executor doesn't already expose these, add them to the observation (read-only; no new writes).
2. **Prompt the behavior.** Extend `DONNA_AGENT_SYSTEM_PROMPT`: when a just-saved/updated case implies
   a future action with a date, propose ONE `create_reminder(task=<next_action>, when_local=<ISO>,
   job_id=<resolved job_id>)` as a WRITE tool call (which the graph turns into an approval card). Only
   when a clear future action/date exists — never for vague text. Gate the whole behavior on
   `config.auto_reminder_suggestions_enabled` (default true): if false, do not auto-propose.
3. **create_reminder wrapper** (`agent_tools.py`): ensure it maps `when_local` → the tool's
   `time_text` and `job_id` → `target_job_id`, so the existing `CreateReminderTool` sets the link and
   metadata. (It likely already does — verify; adjust only the wrapper if needed.)
4. **Approval copy:** natural, e.g. "Want me to remind you to follow up with Steel Door next Tuesday
   at 10:00?" with Confirm/Cancel (reuse the existing approval card path).
5. **De-dupe:** before proposing, check `ReminderRepository.list_for_job(job_id)` (read-only) and do
   NOT propose if an open reminder with a similar task/time already exists.
6. **Manual reminders unaffected:** "remind me tomorrow at 10 to X" still works with no `job_id`.

### Acceptance (006)
- Implied "next week" follow-up → proposed card linked to the correct job; on approve, one
  `Reminder(job_id=…, metadata has chat/user)` created; a second identical turn does not duplicate.
- No reminder without approval. No proposal when no future action/date. No duplicate when an
  equivalent open reminder exists. The created reminder is delivered by the TASK 001 worker tick
  with a job summary (assert via a worker `tick()` in the test).

### Tests (006) — scripted LLM + file-backed SQLite
`tests/e2e/test_auto_reminder_suggestion.py`: implied follow-up → proposed → approved → reminder with
job_id + metadata; no future action → no proposal; duplicate suppression; end-to-end: the created
reminder is picked up by `ReminderDeliveryWorker.tick()` with a job summary. No network.

**Stop, run 006 tests + `scripts/secret_scan.py` + full suite. Only then start 007.**

===================================================================================
## TASK 007 — Streaming Responses (progressive Telegram edits)   (do this SECOND)
===================================================================================

**Goal:** optional streaming so long FINAL replies appear progressively via throttled
`edit_message_text`, behind `config.donna_streaming_enabled` (default off). Telegram has no token
stream — stream LangGraph output and coalesce into ~1 edit/sec.

### Allowed files (007)
```text
app/graphs/donna_agent.py                    (async streaming entrypoint yielding FINAL-response text only)
app/agent/jobhunter_agent.py                 (return/expose a stream when enabled)
app/transport/telegram_delivery.py           (deliver_streaming: placeholder -> throttled edits -> final edit+buttons)
app/transport/telegram_handlers.py           (use streaming delivery when enabled + normal message; else existing deliver)
tests/transport/test_streaming_delivery.py   (new)
docs/RUNTIME_CONFIGURATION.md                (document DONNA_STREAMING_ENABLED + rollback)
```

### Steps (007)
1. **Streaming entrypoint** (`donna_agent.py`): an async generator that yields user-facing text
   increments for the FINAL response ONLY (`stream_mode="messages"` filtered to the `final_response`
   node, or accumulate the final AI message tokens). Never stream approval/tool internals or node names.
2. **Progressive delivery** (`telegram_delivery.py`): `async def deliver_streaming(chat_id, stream, buttons=None)`:
   send a placeholder ("…") to get a `message_id`; accumulate chunks; every ~1s or ~N chars call
   `edit_message_text` with the accumulated, HTML-safe text (reuse the existing formatting/escaping the
   normal `deliver` uses); on completion do a final edit with the full text + any buttons. **Buttons on
   the final edit must be typed `ButtonSpec` through `_build_markup` (never raw dicts).** Handle
   Telegram 429 / "message is not modified" gracefully (skip/backoff); throttle to avoid rate limits.
3. **Handler wiring** (`telegram_handlers.py`): when `config.donna_streaming_enabled` AND the turn is a
   normal message producing a conversational/final answer (NOT an interrupt/approval turn), use
   `deliver_streaming`; otherwise the existing `deliver`. Do not start any poller.
4. **Fallback:** if streaming errors at any point, fall back to a single `deliver` of the final text.
   Never lose or duplicate the reply.

### Acceptance (007)
- Flag off → delivery byte-for-byte the current behavior. Flag on → a long reply updates the SAME
  message progressively and ends with the complete, correctly formatted text + buttons. Throttling
  coalesces rapid chunks into fewer edits (no 429 storm). Approval cards / tool steps are NOT streamed
  as raw text. A streaming failure degrades to one final send.

### Tests (007) — fake bot recording send/edit calls
`tests/transport/test_streaming_delivery.py`: placeholder → progressive edits → final edit with
buttons; throttle coalesces rapid chunks into fewer edits; error on an edit → single final send
fallback; flag off → non-streaming path. No network.

## Definition of done (both)

- Both flags default to their safe value; with `AUTO_REMINDER_SUGGESTIONS_ENABLED` unset behavior is
  the plain agent; with `DONNA_STREAMING_ENABLED=false` delivery is unchanged.
- New tests green; full suite green: `.venv/bin/python -m pytest -q`.
- `scripts/secret_scan.py` clean; `scripts/run_all_debug_checks.py` OK.
- Only Allowed files touched; no Forbidden file changed; no migration; `config.py` untouched.
- Update `STATUS.md`/`HANDOFF.md` (006 then 007 → DONE, with the behavior + flag notes). If those docs
  are outside your allowlist, append the same to a `TASK_006_007_HANDBACK.md` and say so.

## Safety (every step)

No secrets. One poller (these are request/response + edit only). Every write approval-gated + idempotent
(the tools already dedupe). Both behind reversible flags with the non-flag path untouched as rollback.
Tests use temp SQLite / fake bots; never touch real data.
