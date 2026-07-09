# TASK 007 - Controlled Live Beta DonnaGraph Enablement

## Status

Completed.

## Goal

Enable DonnaGraph for the live beta Telegram bot in a controlled, reversible way.

This is the first task that may set `USE_DONNA_GRAPH=true` for the running service.

## Mandatory Pre-Implementation Web Research

Before making rollout decisions, the AI must perform real-time web review of the latest official LangChain/LangGraph documentation.

Required official references:

- `https://docs.langchain.com/oss/python/langgraph/deployment`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/langsmith/observability`

The AI must record reviewed URLs and current rollout/persistence/observability findings before touching the server.

Reviewed on 2026-07-08 14:52 BST:

- Requested `https://docs.langchain.com/oss/python/langgraph/deployment`; current official page is `https://docs.langchain.com/oss/python/langgraph/deploy`.
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/langsmith/observability`

Key findings:

- Official deployment docs describe LangSmith Cloud as managed infrastructure for stateful, long-running agents with persistent state. This project is self-managed through systemd, so rollout safety must be enforced by project runbooks and gates.
- Persistence docs require durable checkpointers for workflow continuity; `MemorySaver`/`InMemorySaver` do not survive restarts.
- Interrupt docs require a checkpointer, stable `configurable.thread_id`, `Command(resume=...)`, JSON-serializable interrupt payloads, and idempotent side effects around interrupt boundaries.
- Observability docs support trace/debug review, but this rollout does not yet have LangSmith tracing configured.

## Preconditions

Do not start this task unless:

- TASK 002 passed.
- TASK 003 passed.
- TASK 004 passed.
- TASK 005 passed.
- TASK 006 passed.
- Server secret scan passed.
- Server debug checks passed.
- One-poller rule verified.
- Rollback command is written down.

Precondition evaluation on 2026-07-08:

- TASK 002 passed.
- TASK 003 passed, but documented a launch blocker: server runtime uses Python 3.10.12 while accepted native interrupt validation used Python 3.11.15.
- TASK 004 passed.
- TASK 005 passed.
- TASK 006 passed, but native server interrupt validation skipped because server Python is 3.10.12.
- Server secret scan passed.
- Server debug checks passed.
- One-poller rule verified.
- Rollback command is written down.

Blocking gate at first attempt:

`docs/RUNTIME_CONFIGURATION.md` and `docs/PRODUCTION_RUNBOOK.md` both require server runtime alignment before enabling `USE_DONNA_GRAPH=true`. That gate is not satisfied.

Decision at first attempt:

Do not set `USE_DONNA_GRAPH=true` yet.

Later resolution:

- Stable Python 3.11.15 was installed on the server.
- Native interrupt bugs were fixed and validated.
- User explicitly authorized controlled enablement.
- `USE_DONNA_GRAPH=true` was set safely, only `jobhunter-ai-v3.service` was restarted, one poller was verified, logs were clean, and rollback was documented.
- TASK 007 is complete.

## Safety Rules

- Do not print secrets.
- Do not print `.env`.
- Do not start a second poller.
- Do not change firewall/security groups.
- Do not delete data.
- Keep rollback one env flag away.

## Work Required

1. Confirm current service status. Completed; service active, MainPID `85055`.
2. Confirm no duplicate pollers. Previously verified in TASK 006; not repeated with live flag.
3. Confirm old V1/V2 runtime absent. Previously verified in TASK 006; not repeated with live flag.
4. Safely update server env to set `USE_DONNA_GRAPH=true`. Blocked by runtime alignment gate.
5. Restart only `jobhunter-ai-v3.service`. Not performed.
6. Verify service active. Completed before any change; service active.
7. Verify logs contain no secrets. Completed in TASK 006; not repeated after flag because flag was not changed.
8. Verify exactly one V3 poller. Completed in TASK 006; no new poller started.
9. Record rollback procedure:
   - set `USE_DONNA_GRAPH=false`;
   - restart `jobhunter-ai-v3.service`.

## Acceptance Criteria

- Service runs with DonnaGraph enabled. Not met; intentionally blocked.
- Exactly one poller is active. Met before attempted enablement; no enablement performed.
- Logs are clean. Met in TASK 006.
- Rollback command is documented. Met.
- No live acceptance claim yet; that happens in TASK 008. Met.

## Blocker

TASK 007 is blocked because the current server runtime is not aligned with the accepted DonnaGraph native interrupt validation path.

Current server runtime:

- Python `3.10.12`;
- `langchain` `1.3.11`;
- `langchain-google-genai` `4.2.7`;
- `pydantic` `2.13.4`;
- `USE_DONNA_GRAPH` remains not set in the running service.

Accepted native interrupt validation:

- Python `3.11.15`;
- local Sprint 17 TASK 001 validation passed with project LangChain/LangGraph versions.

Required unblock decision:

1. install/use a stable Python 3.11+ service runtime on the server and rerun TASK 006 native validation; or
2. explicitly accept the Python 3.10 compatibility path for live beta despite the skipped native interrupt test.

## Validation

Server:

```bash
systemctl status jobhunter-ai-v3.service --no-pager
journalctl -u jobhunter-ai-v3.service -n 120 --no-pager
ps aux | grep -Ei "python|telegram|bot|job|secretary|ai" | grep -v grep
```

Do not print secrets.

## Stop Condition

Stopped before controlled enablement because a mandatory runtime alignment gate is not satisfied. Do not claim launch ready.

## Runtime Unblock Attempt — Python 3.11 Migration (2026-07-08)

### Decision

User selected unblock Option 1: install/use a stable Python 3.11+ service runtime on the server, rebuild the venv, rerun server DonnaGraph validation including native interrupt validation, then resume TASK 007 if all gates pass.

### Official Docs Reviewed (2026-07-08)

- `https://docs.langchain.com/oss/python/langgraph/deploy`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langgraph/graph-api`
- `https://docs.langchain.com/langsmith/observability`

Findings: none of these pages specify a required Python version for LangGraph; the project's Python 3.11 requirement is a project-adopted validation choice, not an upstream LangGraph mandate. Persistence docs confirm production must use a durable checkpointer (`PostgresSaver`, not `MemorySaver`/`InMemorySaver`), `thread_id` must stay under 255 characters, and interrupts require a checkpointer, stable `thread_id`, `Command(resume=...)`, JSON-serializable payloads, and idempotent side effects before the interrupt point (code before `interrupt()` re-runs on resume).

### Python 3.11 Installation Method

- Ubuntu 22.04 (jammy) `python3.11` from the default archive was only `3.11.0~rc1`, not release-stable.
- Added `ppa:deadsnakes/ppa` (`sudo add-apt-repository -y ppa:deadsnakes/ppa`), which provides `python3.11 3.11.15-1+jammy1` — a real stable release matching the accepted local native-interrupt validation version exactly.
- Installed `python3.11 python3.11-venv python3.11-dev`. First install attempt hit a dpkg file-overwrite conflict between the old rc1 minimal package and the new stdlib package; resolved with `sudo apt-get install -y --fix-broken` followed by a clean reinstall. Confirmed all `python3.11*`/`libpython3.11*` packages report `ii` (fully configured) afterward.
- No other repositories, packages, or unrelated services were touched. PostgreSQL and the unrelated `patient-readmission` service were left untouched throughout.

### Venv Rebuild

- Stopped only `jobhunter-ai-v3.service` before touching the venv (verified PostgreSQL remained active and `.env` remained present at `0600` throughout).
- `rm -rf .venv && /usr/bin/python3.11 -m venv .venv` — resulting interpreter: Python 3.11.15.
- `python -m pip install --upgrade pip` then `python -m pip install -e ".[test]"` — succeeded. Resolved framework versions matched the previously observed unpinned server resolution: `langchain 1.3.11`, `langchain-google-genai 4.2.7`, `langgraph 1.2.8`, `langgraph-checkpoint-postgres 3.1.0`, `pydantic 2.13.4`.
- `alembic upgrade head` — ran cleanly, no pending revisions (DB already at head).

### Validation Commands And Results

- `python3 scripts/secret_scan.py` — passed, no secrets detected.
- `USE_DONNA_GRAPH=false python3 scripts/run_all_debug_checks.py` — **all checks passed**, including dependency version check confirming `python: 3.11.15` and all pinned framework versions `[OK]`. This exercises the live, non-DonnaGraph production path end-to-end (reminder create/confirm, mark done, reply context, idempotency) and it is fully healthy on Python 3.11.
- `python3 -m pytest tests/acceptance -q` — **2 failed, 13 passed** (previously 15/15 passed on the server under Python 3.10). Failures:
  - `test_confirm_reminder_creates_normalized_reminder_and_completes_pending` — after a Confirm callback, pending workflow status remained `awaiting_confirmation` instead of transitioning to `completed`.
  - `test_cancel_pending_reminder_is_safe_and_idempotent` — a Cancel callback on a workflow that was still awaiting a missing-time follow-up returned the "should I save it?" prompt instead of the cancellation confirmation message.
  - Both failures reproduce individually (not test-order pollution) and are traced to `DonnaGraphTestHarness.native_interrupts_enabled = sys.version_info >= (3, 11)` in `app/graphs/donna_graph.py`: on Python 3.10 this flag is `False` and the harness used a deterministic compatibility path (no real LangGraph `interrupt()`); on Python 3.11 it is `True` and the harness now exercises the actual native `interrupt()`/`Command(resume=...)` code path, which has a real behavioral bug not caught by the narrower dedicated native-interrupt test.
- `python3 -m pytest tests/ai/test_donna_graph_controlled_planner.py tests/ai/test_donna_graph_guardrails.py -q` — passed, 7 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_db_tools.py tests/e2e/test_donna_graph_persistence.py tests/e2e/test_donna_graph_checkpoint_interrupts.py -q` — **3 failed, 7 passed**. The 3 failures (`test_db_backed_reminder_create_flow_is_normalized_and_idempotent`, `test_pending_reminder_state_survives_separate_requests_and_confirm_is_idempotent`, `test_cancel_resumes_persisted_pending_state_without_creating_reminder`) all raise `KeyError: 'user_id'` inside `_context_retrieval_node` with `state={}` during a `Command(resume=...)` invocation — the graph state is not being reconstructed correctly on resume for the DB-backed/persistent-checkpointer scenarios once native interrupts are active.
- `USE_DONNA_GRAPH=true python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` — **1 failed, 7 passed**. `test_feature_flag_enabled_routes_messy_reminder_through_donna_graph_adapter` raises `KeyError: 'thread_id'` reading `second.metadata["thread_id"]` after a time-follow-up message resumes the same underlying native-interrupt bug through the full `JobHunterAgent` adapter path.
- `python3 -m pytest tests/e2e/test_donna_graph_native_interrupts_py311.py -q` — **passed, 1 passed, not skipped**. This narrow dedicated test (single missing-time + single approval interrupt/resume scenario) does not exercise the DB-backed/persistent-checkpointer paths where the bug appears, so it does not catch this regression by itself.

### Root Cause Summary (Sanitized)

Enabling native LangGraph interrupts (automatic once the service runs Python ≥ 3.11) exposes a real, previously-undetected bug in DonnaGraph's resume handling: `_context_retrieval_node` (and downstream nodes) can receive an empty state (`{}`) instead of the full checkpointed state when a node resumes via `Command(resume=...)` in the DB-backed/persistent-checkpointer configuration, causing `KeyError` on required fields (`user_id`, and consequently no `thread_id` surfaced to the adapter). Python 3.10's compatibility fallback path never exercised real `interrupt()`/resume semantics, so this bug was invisible until the runtime was aligned to Python 3.11.

### Whether DonnaGraph Was Enabled

**No.** `USE_DONNA_GRAPH` was never set to `true` on the live service. It remains unset/disabled throughout this task.

### Final Service Status

- `jobhunter-ai-v3.service` active, MainPID `88881`.
- Running interpreter: `/usr/bin/python3.11` (Python 3.11.15).
- Exactly one V3 poller process; old V1/V2 process count `0`.
- `.env` permissions `0600`, not printed or modified.
- `USE_DONNA_GRAPH` not set in the running process environment.
- Recent service logs: `0` secret-pattern hits; clean polling startup observed for the new PID.
- PostgreSQL and unrelated services (including `patient-readmission`) untouched.

### Decision Required

### Question
TASK 007 unblock Option 1 (Python 3.11+ runtime) is now infrastructurally complete — the server runs the same stable Python 3.11.15 as the accepted local native-interrupt validation. However, running the fuller DonnaGraph validation suite under real native interrupts surfaced a genuine resume-state bug that did not exist in the Python 3.10 compatibility path. TASK 007 cannot proceed to `USE_DONNA_GRAPH=true` until this is fixed.

### Options
A. Fix the native-interrupt resume state bug in `app/graphs/donna_graph.py` (`_context_retrieval_node` and the resume flow around `Command(resume=...)` for DB-backed/persistent-checkpointer scenarios), rerun the full validation suite, and only then resume TASK 007 enablement.
B. Do not fix now; keep the server on Python 3.11 with DonnaGraph disabled indefinitely and revisit TASK 007 in a dedicated follow-up task.

### Recommendation
Option A. The server runtime alignment work is done and safe to keep (it also benefits the existing non-DonnaGraph production path, which is fully green on Python 3.11). But the newly discovered native-interrupt resume bug is a correctness bug in the DonnaGraph implementation itself, not a runtime/environment problem, and must be fixed and re-validated before any live enablement.

### Reason
Per the mandatory safety rules for this task: do not weaken tests, do not enable DonnaGraph on a failing gate, and do not hide failures. The bug is reproducible, isolated, and specific to native interrupt resume with the DB-backed/persistent-checkpointer configuration — exactly the configuration TASK 007/008 would use in live beta.

### Exact Next Step

Do not proceed to TASK 007 enablement. Next task should fix the native-interrupt resume state bug in `app/graphs/donna_graph.py`, then rerun (in order): `tests/acceptance`, `tests/ai/test_donna_graph_controlled_planner.py`, `tests/ai/test_donna_graph_guardrails.py`, `tests/e2e/test_donna_graph_db_tools.py`, `tests/e2e/test_donna_graph_persistence.py`, `tests/e2e/test_donna_graph_checkpoint_interrupts.py`, `tests/e2e/test_jobhunter_agent_donna_graph_adapter.py` (with `USE_DONNA_GRAPH=true`), and `tests/e2e/test_donna_graph_native_interrupts_py311.py`, both locally and on the server, before resuming TASK 007.

## Native-Interrupt Resume Bug Fix (2026-07-08, continued)

### Root Cause (Full Analysis)

Investigation of the failures found **three distinct, real bugs** in `app/graphs/donna_graph.py`, all only reachable through the native LangGraph `interrupt()`/`Command(resume=...)` path (`native_interrupts_enabled = sys.version_info >= (3, 11)`). Python 3.10's deterministic compatibility fallback never exercised this path, so none of these were previously visible.

1. **Misrouted callback resume (`handle_callback`).** The native-resume branch treated *any* pending workflow as if it were paused at the `approval_interrupt` node, sending an approval-shaped `resume_value` (`{"decision": ..., "action": ..., "workflow_id": ...}`) regardless of which interrupt was actually active. When a user pressed Cancel while the workflow was still paused at `missing_time_interrupt` (waiting for a time reply, not an approval), the dict got fed into `_missing_time_interrupt_node`'s time-text parser as if it were the user's typed time, producing garbled/wrong state and routing into the approval node instead of cancelling. This is what produced the "Got it — remind you to go to the gym with Sasan at 11:30. Should I save it?" response instead of "Done — I won't set that reminder." in `test_cancel_pending_reminder_is_safe_and_idempotent`.
   - Fix: only take the native resume branch when `pending.get("status") == "awaiting_confirmation"` (i.e., the workflow is genuinely paused at the approval interrupt). Otherwise fall through to the existing `_callback_graph` path, which already handles cancel/confirm correctly and deterministically regardless of workflow phase (this is the same path Python 3.10 always used).

2. **Hardcoded reminder time in the approval message (`_approval_node`).** The confirmation prompt literally hardcoded the string `"at 11:30"` instead of formatting the actual `normalized_datetime_local`. This is a genuine, Python-version-independent product bug (any reminder time other than 11:30 would display the wrong time in the confirmation prompt); it was previously masked because the buggy routing in (1) meant this code path wasn't being reliably exercised/asserted the same way, and no test happened to assert the literal prompt text for a non-11:30 time.
   - Fix: added `_format_time_for_display(datetime_local)` helper that parses the ISO `normalized_datetime_local` and formats it as `HH:MM`, with a safe fallback ("the requested time") if parsing fails. `_approval_node` now uses this instead of the hardcoded string.

3. **Stale `pending_workflow` after tool execution (`_tool_execution_node` / `_persistence_node`).** On native-interrupt resume, `state["pending_workflow"]` inside `_approval_interrupt_node` is the checkpoint-restored object from *before* the interrupt (status still `"awaiting_confirmation"`). Tool execution (`_execute_create_reminder` / `_execute_create_reminder_real`) correctly mutates the harness's authoritative cache (`self._pending_by_workflow_id[workflow_id]`) to `status="completed"`, but never updates `state["pending_workflow"]` itself. The final `_persistence_node` then re-indexes the **stale** `state["pending_workflow"]` back into `self._pending_by_workflow_id`, silently reverting the cache's status back to `"awaiting_confirmation"`. This caused two symptoms: (a) `result.pending_workflow["status"]` stayed `"awaiting_confirmation"` instead of `"completed"` even though the reminder was correctly created (`test_confirm_reminder_creates_normalized_reminder_and_completes_pending`), and (b) duplicate Confirm callbacks re-executed the create-reminder tool instead of hitting the idempotent "already set" branch (`test_db_backed_reminder_create_flow_is_normalized_and_idempotent`).
   - Fix: after `_tool_execution_node` runs a handler, if the tool call's `args["workflow_id"]` is present in `self._pending_by_workflow_id`, resync `state["pending_workflow"]` from that authoritative cache entry before returning.

4. **Ephemeral per-instance checkpointer for durable/DB-backed scenarios.** Separate `DonnaGraphTestHarness` instances constructed with the same `session_factory` (simulating separate requests hitting a durable backend, exactly as `JobHunterAgent._handle_with_donna_graph` does — a fresh harness per Telegram message) each defaulted to a **brand new `InMemorySaver()`** when no explicit `checkpointer` was injected. The second harness instance's checkpointer has no record of the first instance's interrupted graph run for that `thread_id`, so `Command(resume=...)` against it resumes into an effectively empty state, and `_context_retrieval_node` raises `KeyError: 'user_id'`. In real production this is masked because `app/main.py` always injects one process-level checkpointer into `JobHunterAgent` (per TASK 002), but the DB-backed test harness paths (`tests/e2e/test_donna_graph_persistence.py`, and `tests/e2e/test_jobhunter_agent_donna_graph_adapter.py`, which does not inject an explicit checkpointer) do not, and neither would any future caller that relies on `persistent_state=True` without separately wiring a shared checkpointer.
   - Fix: added a module-level `_SHARED_CHECKPOINTERS` (`weakref.WeakKeyDictionary`) cache and `_default_checkpointer_for(session_factory, persistent_state)`. When `persistent_state` is true and a `session_factory` is provided but no explicit `checkpointer` is injected, the harness now looks up (or creates once and reuses) an `InMemorySaver` keyed by the `session_factory` object's identity — mirroring how a real durable checkpointer (e.g. `PostgresSaver`) would behave: multiple instances pointed at the same backing store see the same checkpoints. Pure in-memory/ephemeral harnesses (`persistent_state=False`, the default used by nearly all acceptance tests) are unaffected — no cross-test state-sharing risk introduced.

### Files Changed

- `app/graphs/donna_graph.py` only:
  - `handle_callback`: guarded native-interrupt resume branch to require `pending.get("status") == "awaiting_confirmation"`.
  - `_approval_node`: replaced hardcoded `"at 11:30"` with `_format_time_for_display(state.get("normalized_datetime_local"))`.
  - Added module-level `_format_time_for_display(...)` helper.
  - `_tool_execution_node`: resync `state["pending_workflow"]` from `self._pending_by_workflow_id` after tool execution when a `workflow_id` is present.
  - Added module-level `_SHARED_CHECKPOINTERS` weak-key cache and `_default_checkpointer_for(...)` helper; `__init__` now resolves its default checkpointer through this helper instead of always constructing a fresh `InMemorySaver()`.
  - Added `import weakref`.

No test files were modified. No behavior beyond this bug fix was deployed. `USE_DONNA_GRAPH` was not touched.

### Tests Passed (Local, Python 3.11.15 in `/tmp/ai-secretary-py311-venv`, dependency versions matched to server: langchain 1.3.11, langgraph 1.2.8, pydantic 2.13.4)

- `tests/acceptance` — 15 passed (was 2 failed, 13 passed).
- `tests/e2e/test_donna_graph_native_interrupts_py311.py` — 1 passed, not skipped.
- `tests/e2e/test_donna_graph_db_tools.py`, `tests/e2e/test_donna_graph_persistence.py`, `tests/e2e/test_donna_graph_checkpoint_interrupts.py` — 10 passed (was 3 failed, 7 passed).
- `tests/ai/test_donna_graph_controlled_planner.py`, `tests/ai/test_donna_graph_guardrails.py` — 7 passed (unchanged).
- `USE_DONNA_GRAPH=true tests/e2e/test_jobhunter_agent_donna_graph_adapter.py` — 8 passed (was 1 failed, 7 passed).
- `tests/e2e` (full directory) — 40 passed.
- `tests/agent` — 23 passed.
- `python scripts/secret_scan.py` — passed.
- `USE_DONNA_GRAPH=false python scripts/run_all_debug_checks.py` — all passed, confirming Python 3.11.15 and all pinned framework versions.
- Full `tests/` directory (excluding `tests/presentation` and `tests/integration`) — 195 passed, 5 skipped.
- **Pre-existing, unrelated failures confirmed out of scope**: `tests/presentation/test_buttons.py`, `tests/presentation/test_reminder_cards.py`, `tests/integration/test_tools_flow.py`, `tests/integration/test_telegram_transport.py` (11 tests) fail identically on the current Python 3.9 dev venv *before any of these changes* — confirmed by running the same files there. These are unrelated to DonnaGraph/native-interrupts (aiogram/pydantic version-drift and a timezone-suffix formatting difference) and were not touched.
- Also reran the full suite on the local Python 3.9 dev venv (`.venv`, compatibility path) to confirm no regression: `tests/acceptance` 15 passed, `tests/e2e` 39 passed/1 skipped (native-interrupt test correctly skips), `tests/agent` 23 passed, secret scan passed, `run_all_debug_checks.py` passed, `USE_DONNA_GRAPH=true tests/e2e/test_jobhunter_agent_donna_graph_adapter.py` 8 passed.

### Server Validation (Python 3.11.15, after deploying only `app/graphs/donna_graph.py`)

- `python3 -m pytest tests/acceptance -q` — 15 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_native_interrupts_py311.py -q` — 1 passed, not skipped.
- `python3 -m pytest tests/ai/test_donna_graph_controlled_planner.py tests/ai/test_donna_graph_guardrails.py -q` — 7 passed.
- `python3 -m pytest tests/e2e/test_donna_graph_db_tools.py tests/e2e/test_donna_graph_persistence.py tests/e2e/test_donna_graph_checkpoint_interrupts.py -q` — 10 passed.
- `USE_DONNA_GRAPH=true python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` — 8 passed.
- `python3 scripts/secret_scan.py` — passed.
- `USE_DONNA_GRAPH=false python3 scripts/run_all_debug_checks.py` — all passed, confirming Python 3.11.15 and all pinned framework versions.

**All server validation passed.**

### DonnaGraph Enabled?

**No.** `USE_DONNA_GRAPH` was never set to `true` on the live service during this fix. After deploying the fixed `donna_graph.py`, the service was restarted (cache cleared, only `jobhunter-ai-v3.service` restarted) so the running process matches the code on disk; `USE_DONNA_GRAPH` remains unset. Post-restart verification: service active, MainPID `90074`, exactly one V3 poller, `0` old V1/V2 processes, `.env` at `0600`, `0` secret-pattern log hits, clean polling startup.

### Exact Next Step (superseded — see Controlled Enablement section below)

TASK 007's runtime-alignment gate (Python 3.11.15) and its native-interrupt resume bug gate are both now closed — all listed validation commands pass locally and on the server, with DonnaGraph left disabled throughout. Per this task's explicit scope ("do not enable live DonnaGraph," "do not start TASK 008"), controlled enablement itself was **not** performed here. TASK 007 is unblocked and ready for its own explicit next step: safely set `USE_DONNA_GRAPH=true` in the protected server env, restart only `jobhunter-ai-v3.service`, and run the TASK 007 acceptance/rollback verification steps — as a deliberate, separately-authorized action.

## Controlled Live Beta Enablement (2026-07-08, continued)

### Authorization

User explicitly authorized the live flag flip in this step, after reviewing the runtime-alignment and native-interrupt bug-fix work above.

### Pre-Change Verification

All 6 required pre-checks passed before touching `.env`:

1. Service active: `active`, MainPID `90074`.
2. Exactly one V3 poller: `1`.
3. No old V1/V2 runtime: `0`.
4. `.env` exists, permissions `600`.
5. Running process `USE_DONNA_GRAPH`: not set.
6. Recent log secret-pattern hits: `0`.

Also confirmed: PostgreSQL active (untouched throughout), and the `USE_DONNA_GRAPH` key did not yet exist in the server `.env` (confirmed by key-name-only grep, no values printed).

### Change Made

- Appended `USE_DONNA_GRAPH=true` to `/home/ubuntu/JobHuntingAiSecretaryV3/.env` (key did not previously exist, so appended rather than replaced). File contents were never printed or displayed at any point.
- Restored `.env` permissions to `600` immediately after the edit (owned by `ubuntu:ubuntu`, no `sudo` required).
- Restarted only `jobhunter-ai-v3.service` (`sudo systemctl restart jobhunter-ai-v3.service`). No other service was touched.

### Post-Change Verification

- Service active: `active`, MainPID `90757` (new PID confirms restart took effect).
- Exactly one V3 poller: `1`.
- No old V1/V2 runtime: `0`.
- Running process `USE_DONNA_GRAPH`: confirmed present and equal to `true` by classification check only (`grep -q "^USE_DONNA_GRAPH=true$"` against `/proc/<pid>/environ`, contents never printed).
- `.env` permissions: `600`.
- Recent log secret-pattern hits: `0`.
- PostgreSQL: still active, untouched.
- Log tail shows clean shutdown of the previous process and clean polling startup of the new one (`Starting Telegram Bot in polling mode`, `Webhook cleanup completed before polling`, `Start polling`, `Run polling for bot @SoroushJobHunterAi_Bot`) — no errors, no secrets.

### Rollback Command (verified procedure, not executed — enablement succeeded)

```bash
# 1. Set the flag back to false in /home/ubuntu/JobHuntingAiSecretaryV3/.env
sed -i "s/^USE_DONNA_GRAPH=.*/USE_DONNA_GRAPH=false/" /home/ubuntu/JobHuntingAiSecretaryV3/.env
chmod 600 /home/ubuntu/JobHuntingAiSecretaryV3/.env

# 2. Restart only the service
sudo systemctl restart jobhunter-ai-v3.service

# 3. Verify
sudo systemctl is-active jobhunter-ai-v3.service
pgrep -af "JobHuntingAiSecretaryV3/.venv/bin/python" | grep -v grep | wc -l   # expect 1
```

This is one env-flag edit plus one service restart away at all times.

### Whether DonnaGraph Is Enabled

**Yes.** `USE_DONNA_GRAPH=true` is now set in the live server `.env` and confirmed present (by classification, not by value-printing) in the running `jobhunter-ai-v3.service` process (MainPID `90757`).

### Real Telegram Acceptance

Not run in this step, per explicit instruction. Real Telegram acceptance testing and rollback-gate verification belong to TASK 008, which has not been started.

### Launch Readiness Claim

Not made. This step only confirms controlled, reversible enablement — it does not constitute a "launch ready" or "live beta ready" verdict. That verdict is TASK 009's responsibility, after TASK 008 completes.

### Exact Next Step

TASK 007 controlled enablement is complete. The next task is **TASK 008 — Live Beta Acceptance And Rollback Gate**, to be started as its own separately-authorized step. TASK 008 owns real Telegram acceptance testing and rollback-gate verification with DonnaGraph live.
