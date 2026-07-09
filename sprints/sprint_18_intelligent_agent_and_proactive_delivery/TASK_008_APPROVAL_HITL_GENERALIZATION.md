# TASK 008 — Approval / HITL Generalization (scenario buttons for every sensitive write)

## Objective

Generalize the approval system so every sensitive/destructive action (save application, update case, close case, delete case, delete reminder, auto-reminder) renders a clear, scenario-appropriate approval card with correct buttons and callback data, and resumes the agent safely on the user's choice. Today only reminder Confirm/Cancel exists.

## Depends On

- TASK_005 (agent + approval interrupt), TASK_003 (write tools).

## Why This Must Happen

The bounded agent gates all writes behind approval. Those gates need real, distinct UI per scenario (a "Delete this case?" card must look and behave differently from "Save this application?"), with callback data that round-trips through `telegram_callbacks.py` without breaking (recall the `:` vs `_` callback-data bug from Sprint 17).

## Read First (mandatory)

- `REFERENCES.md` → "Human-in-the-loop / interrupts".
- `app/presentation/buttons.py` (`ButtonSpec.validate`, `build_interrupt_keyboard` — callback_data must start with `agent:` and stay ≤64 bytes; must not contain a `:` inside a segment that would break `data.split(":")`).
- `app/transport/telegram_callbacks.py` (parses `agent:<domain>:<action>:<target_id>` with `.split(":")`).
- `app/agent/jobhunter_agent.py` (`_donna_graph_callback_action`, `_donna_graph_callback_payload`, `_buttons_from_donna_state`).

## Allowed Files

```text
app/presentation/approval_cards.py   (new: per-scenario approval cards)
app/presentation/buttons.py          (add generalized approval keyboard builders + new domains)
app/transport/telegram_callbacks.py  (route new approval domains/actions to resume)
app/agent/jobhunter_agent.py         (map new callbacks to agent resume payloads)
app/graphs/donna_agent.py            (build the approval payload + buttons per pending write)
tests/presentation/test_approval_cards.py  (new)
tests/transport/test_approval_callbacks.py (new)
```

## Forbidden Files / Actions

Do not:
- Put a `:` inside a callback_data segment (thread ids/target ids use `_`). Keep callback_data ≤64 bytes.
- Auto-approve destructive actions.
- Return plain dicts where typed `ButtonSpec` objects are required (Sprint 17 bug — the delivery layer needs `ButtonSpec`).
- Leak internal payloads into the visible card.

## Requirements (step by step)

1. **Approval payload schema (agent side):** each pending write produces a JSON-serializable payload: `{action, title, summary, args, approval_id, options: [{label, decision}]}`. `approval_id` is stable (derived from thread_id + action + target, using `_` not `:`).
2. **Scenario cards (`approval_cards.py`):** builders like `build_save_application_approval(extraction)`, `build_update_case_approval(job, event)`, `build_close_case_approval(job)`, `build_delete_case_approval(job)` (extra-cautious wording + a distinct confirm), `build_reminder_approval(task, when, job?)`. Each returns a `Card` + a `List[List[ButtonSpec]]`.
3. **Button domains (`buttons.py`):** add generalized builders returning `ButtonSpec` with callback_data like `agent:appr:approve:<approval_id>` / `agent:appr:reject:<approval_id>`. For destructive deletes, use a distinct action (e.g. `agent:appr:confirmdelete:<id>`) so an accidental tap is less likely. Validate ≤64 bytes; `approval_id` must be short (cap the thread key).
4. **Callback routing (`telegram_callbacks.py` + adapter):** parse the `appr` domain, map to a `Command(resume={"decision": ..., "approval_id": ...})` for the agent thread, and answer the callback. Duplicate taps must be idempotent (underlying tools dedupe).
5. **Resume in the agent:** the `approval_interrupt` resumes; on approve → `tool_execution` runs the real write; on reject → the agent is told the user declined and composes a natural acknowledgement.

## Acceptance Criteria

- Each write scenario renders a distinct, clear card with correct buttons (typed `ButtonSpec`).
- Delete uses a more cautious confirm than close.
- All callback_data validates (≤64 bytes, `agent:` prefix, no `:`-in-segment breakage) and round-trips through the parser to the correct resume.
- Approve executes exactly one write (idempotent on duplicate tap); reject writes nothing and yields a natural reply.
- No internal payloads/ids leak into visible text.

## Tests Required

- `tests/presentation/test_approval_cards.py`: each builder returns a valid card + `ButtonSpec` rows; delete wording is distinct.
- `tests/transport/test_approval_callbacks.py`: callback_data parses correctly; approve/reject map to the right resume; duplicate approve is safe; oversized ids are capped.

## Rollback

Part of the `USE_DONNA_AGENT` path. Until this lands, TASK_005 uses the existing Confirm/Cancel reminder buttons as a stopgap.

## Handoff Update Required

Update STATUS.md/HANDOFF.md with the final callback_data grammar and approval payload schema.

## Prompt To Use

```text
Read control files, GOAL.md, REFERENCES.md, this task, TASK_005, and app/presentation/buttons.py +
app/transport/telegram_callbacks.py. Implement ONLY TASK 008: generalized scenario approval cards +
typed ButtonSpec keyboards + callback routing to agent resume. Respect the `_`-not-`:` callback rule
and the 64-byte limit. Tests for cards + callbacks. Run tests + secret scan. Update STATUS and HANDOFF.
```
