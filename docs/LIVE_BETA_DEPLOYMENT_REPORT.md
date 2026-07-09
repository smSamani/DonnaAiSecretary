# Live Beta Deployment Report

Date/time: 2026-07-07 08:40 BST
Server: `<SERVER_IP>`
Target path: `/home/ubuntu/JobHuntingAiSecretaryV3`
Service: `jobhunter-ai-v3.service`

## Verdict

LIVE BETA RUNNING WITH DONNA PERSONA & CONVERSATION UX UPDATE

V3 is deployed, installed, migrated, enabled, and running as a single systemd poller. The conversational persona, reply context parsing, and UX polish update (TASK 086) has been successfully deployed and verified.

## Local Readiness Checks

Before deployment:

- `pytest tests/agent tests/ai tests/transport tests/utils -q` (48/48 passed)
- `python3 scripts/run_all_debug_checks.py` (All 14 tests passed)
- `python3 scripts/secret_scan.py` (Passed)

## Deployment Method

Updated existing clean V3 server folder:

- `/home/ubuntu/JobHuntingAiSecretaryV3`

Copied local V3 code with `rsync`, excluding:

- `.git/`
- `.venv/`
- `.pytest_cache/`
- `__pycache__/`
- `.env`
- `.DS_Store`
- scratch patch files
- `test_output.log`

No old V1/V2 server code was restored.
Did NOT overwrite the `.env` file on the server.

## Server Checks

Passed on server after code sync:

- `python3 scripts/secret_scan.py` (Passed, No secrets detected)
- `python3 scripts/run_all_debug_checks.py` (All tests passed)
- Python cache `__pycache__` cleared successfully.

## Systemd Service

Restarted service safely:
- `sudo systemctl restart jobhunter-ai-v3.service`

Service state:
- active (running)
- Main PID correctly attached to `python -m app.main`
- Start polling successful

## Runtime Verification

Verified:

- `jobhunter-ai-v3.service` is running.
- Exact V3 poller process count is `1`.
- Old V1/V2 processes are NOT running.
- No "Sandbox E2E Test" spam on startup.
- No secrets exposed in logs.
- The `Donna` persona is fully embedded and handles contextual clarification correctly.
- Telegram markdown to HTML conversion safely parses lists and bold text avoiding Telegram ParseMode crashes.

## Next Step

Send controlled live beta messages from the allowed Telegram account and verify:

1. Conversational logic (General chatting).
2. Reply context tracking (Replying to an old message and asking "What did you say?").
3. Missing info clarification logic ("save note" -> "which company?").
4. Markdown formatting cleanly renders as HTML in Telegram without raw asterisks.

## Live Beta Callback Fix

Date/time: 2026-07-07

### Root Cause

Telegram inline Confirm/Cancel buttons used valid callback data:

- `agent:int:confirm:<thread_id>`
- `agent:int:cancel:<thread_id>`

The callback handler filter also matched correctly:

- `F.data.startswith("agent:")`

The actual bug was that `telegram_callbacks.router` was not registered with the aiogram `Dispatcher`. `TelegramApp.register_handlers()` registered only the message router, so `CallbackQuery` updates were silently dropped by aiogram.

### Fix

Updated `app/transport/telegram_app.py` so `register_handlers()` imports and registers both routers:

- message router from `app.transport.telegram_handlers`;
- callback router from `app.transport.telegram_callbacks`.

The method still injects dispatcher kwargs and preserves idempotent `_handlers_registered` behavior.

### Regression Coverage

Updated `tests/transport/test_telegram_app.py` to prove:

- message router is registered;
- callback router is registered;
- dispatcher kwargs are injected;
- `register_handlers()` remains idempotent and does not duplicate routers.

Existing callback handler tests continue to validate authorized, unauthorized, and invalid callback behavior.

### Tests Run

Local:

- `source .venv/bin/activate && python3 -m pytest tests/transport/test_telegram_app.py tests/transport/test_telegram_callbacks.py -q` - passed, 9 tests.
- `source .venv/bin/activate && python3 -m pytest tests/transport tests/agent tests/e2e -q` - passed, 58 tests.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.

Server:

- `python3 scripts/secret_scan.py` - passed.
- `python3 scripts/run_all_debug_checks.py` - passed.
- Server-side router registration assertion passed:
  - `MESSAGE_ROUTER_REGISTERED=True`
  - `CALLBACK_ROUTER_REGISTERED=True`
  - `ROUTER_COUNT=2`
  - `IDEMPOTENT=True`

### Deployment

The fix was rsynced to `/home/ubuntu/JobHuntingAiSecretaryV3` without overwriting `.env`.

Server service restarted:

- `jobhunter-ai-v3.service`

Post-restart state:

- service active;
- V3 poller process count: `1`;
- fresh logs show polling startup and webhook cleanup;
- no secrets were printed.

### Manual Retest Checklist

1. Send:
   `Mishe yadam bendazi ke farda ba Sasan beram bashgah?`
2. Donna should show Confirm/Cancel buttons.
3. Press Confirm.
   Expected:
   - callback is handled;
   - Telegram spinner stops;
   - reminder is created or confirmation message appears.
4. Start another reminder.
5. Press Cancel.
   Expected:
   - callback is handled;
   - Telegram spinner stops;
   - Donna replies: `Done - I won't set that reminder.`

## Live Beta Deployment Recovery - Accidental Rsync

Date/time: 2026-07-07

### Incident

During a scoped live-beta bug-fix deployment, an unsafe `rsync --relative ... ./` command copied more than intended into `/home/ubuntu/JobHuntingAiSecretaryV3`.

Impact confirmed:
- Server `.env` was overwritten. It existed with `0644` permissions and was missing `TELEGRAM_AGENT_TIMEOUT_SECONDS`.
- Server `.venv` was overwritten by the local macOS virtualenv. `pyvenv.cfg` pointed to Xcode and `.venv/bin/python3` was a broken symlink.

No service restart had occurred before recovery began, so the pre-restart process was still running with the correct live-beta environment.

### Recovery

- Recovered required environment variables from the running `jobhunter-ai-v3.service` process environment into `.env.recovered.from.running.process`.
- Did not print or expose secret values.
- Restored `/home/ubuntu/JobHuntingAiSecretaryV3/.env` from the recovered process environment.
- Set `.env` permissions to `0600`.
- Verified all required env keys were present by key name only.
- Removed only `/home/ubuntu/JobHuntingAiSecretaryV3/.venv`.
- Recreated `.venv` on Ubuntu with Python `3.10.12`.
- Installed project and test extras using `pip install -e ".[test]"`.
- Confirmed `.venv/bin/python3` points to `/usr/bin/python3`.

### Validation

Server validation before restart:
- `python3 scripts/secret_scan.py` - passed.
- `python3 scripts/run_all_debug_checks.py` - passed.
- Telegram delivery debug skipped real sending unless `RUN_REAL_TELEGRAM_DELIVERY=1` is set.

Service restart:
- `sudo systemctl restart jobhunter-ai-v3.service` completed.
- `jobhunter-ai-v3.service` is active.
- Main PID after restart: `61369`.
- Exact V3 poller process count: `1`.
- Old V1/V2 process count: `0`.
- `.env` permissions: `0600`.
- `.venv` is Linux-created.
- Recent logs contain no known secrets from `.env`.
- Recent logs show Telegram polling startup.

### Future Deploy Rule

Do not use `rsync --relative ... ./` for scoped deploys.

Use either a full project sync with explicit excludes, or scoped file sync without trailing `./`.

## Live Beta Donna Reasoning Planner Fix

Date/time: 2026-07-07

### Root Cause

Donna's reminder flow was technically correct but too mechanical:
- reminder creation used raw `request.text` as the final reminder task;
- pending reminder state did not preserve normalized task/date intelligence;
- confirmation callbacks resumed workflows, but the saved reminder could remain raw Finglish;
- reminder action callbacks could still reach a generic clarification path.

### Fix

Added a controlled Donna Reasoning Planner:
- structured Pydantic output only;
- optional structured LLM planning with deterministic fallback;
- no direct tool execution;
- no dynamic tool invention;
- no unbounded ReAct loop.

The planner now normalizes messy Finglish reminder input. Example:
- input: `mishe farda yadam bendazi ke ba sasan beram bashgah`
- normalized reminder task: `Go to the gym with Sasan`
- missing field: `time`

Pending reminder rows now store normalized task/date/language metadata. When the user replies `11:30 sobh`, Donna combines the pending date and normalized task with the supplied time before showing Confirm/Cancel.

Reminder action callbacks were hardened:
- Mark Done routes directly to the reminder action workflow;
- Cancel Reminder confirms through the button intent and cancels naturally;
- Edit Time asks a natural follow-up;
- raw `Needs clarification` is not shown for these callback paths.

### Local Validation

- `python3 -m pytest tests/ai tests/agent tests/e2e tests/transport tests/utils -q` - passed, 77 tests.
- `python3 scripts/run_all_debug_checks.py` - passed.
- `python3 scripts/secret_scan.py` - passed.

### Deployment

Deployed using a scoped tarball containing only explicit code/test/doc paths. `.env` and `.venv` were not included.

Server validation:
- targeted planner/callback/reminder e2e tests passed: 17 tests;
- broader server suite passed: 77 tests;
- `python3 scripts/run_all_debug_checks.py` passed;
- `python3 scripts/secret_scan.py` passed.

Deployment note:
- macOS AppleDouble `._*` sidecar files were created by the tar command and caused `compileall` to reject null-byte pseudo-files.
- Only those `._*` sidecar artifacts were removed from the V3 project.
- Checks were rerun and passed before restart.

Service state after restart:
- `jobhunter-ai-v3.service` active;
- exact V3 poller count: `1`;
- old V1/V2 process count: `0`;
- `.env` permissions: `0600`;
- recent logs contain no known secrets;
- Telegram polling startup observed.

### Manual Retest Checklist

1. Send `Salam`.
2. Send `Khoobi?`.
3. Send `mishe farda yadam bendazi ke ba sasan beram bashgah`.
4. Reply `11:30 sobh`.
5. Press Confirm.
   Expected task: `Go to the gym with Sasan` or similarly clean normalized text.
6. Press Mark Done.
   Expected: reminder marked done naturally.
7. Create another reminder and press Cancel Reminder.
   Expected: cancelled naturally.
8. No `Needs clarification` or raw `missing_` codes anywhere.

## Sprint 17 Dry-Run Deployment With DonnaGraph Disabled

Date/time: 2026-07-08 14:48 BST

Server: `<SERVER_IP>`

Target path: `/home/ubuntu/JobHuntingAiSecretaryV3`

### Purpose

Deploy the latest launch-readiness code while keeping DonnaGraph disabled. This was a dry-run deployment only; it did not enable live DonnaGraph behavior.

### Official Docs Reviewed

- `https://docs.langchain.com/oss/python/langgraph/deploy`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langchain/agents`

Relevant findings:

- The official LangGraph deployment page currently lives at `/deploy`.
- Managed LangGraph deployment through LangSmith Cloud handles persistent state for hosted agents; this project is currently self-managed through systemd, so local operational gates remain required.
- Durable checkpointers are required for production graph continuity; memory-only checkpointers are not restart-safe.
- Agent harnesses own model/tool/context/checkpointer concerns; Telegram remains transport-only.

### Local Validation Before Deploy

- `source .venv/bin/activate && python3 -m pytest tests/agent tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 31 passed.
- `source .venv/bin/activate && python3 -m pytest tests/transport -q` - passed, 23 passed.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

### Server Preflight

- `.env` existed and remained protected with `0600` permissions.
- `USE_DONNA_GRAPH` was not set in `.env`.
- `jobhunter-ai-v3.service` was active before deployment.
- Existing MainPID before restart was `62871`.
- Exactly one V3 poller process was found.
- No old V1/V2 job runtime process was found.
- Docker listed no relevant jobhunter containers.
- PostgreSQL and unrelated patient-readmission service were left untouched.

### Deployment Method

The first rsync command failed before connecting because the SSH key path was quoted incorrectly inside the `-e` argument. It did not touch the server.

The successful deployment used full project sync with explicit excludes and no `--relative`:

- excluded `.git/`;
- excluded `.venv/`;
- excluded `.env`;
- excluded `.env.*`;
- excluded `__pycache__/`;
- excluded `.pytest_cache/`;
- excluded `.DS_Store`;
- excluded `patch_*.py`;
- excluded `*.pyc`.

Server `.env` and `.venv` were preserved. Server `.env` was not printed or overwritten.

### Server Install And Migration

- Installed with `python -m pip install -e ".[test]"`.
- Ran `alembic upgrade head`.
- Server venv remained Ubuntu-created with Python `3.10.12`.

Note: the server dependency resolver currently has newer unpinned LangChain/LangGraph packages than local development:

- `langchain` `1.3.11`;
- `langchain-google-genai` `4.2.7`;
- `langgraph` `1.2.8`;
- `langgraph-checkpoint-postgres` `3.1.0`;
- `pydantic` `2.13.4`.

This is acceptable for the disabled-DonnaGraph dry run, but Sprint 17 still has a runtime-alignment blocker before live DonnaGraph enablement.

### Server Validation Before Restart

- `python3 scripts/secret_scan.py` - passed.
- `USE_DONNA_GRAPH=false python3 scripts/run_all_debug_checks.py` - passed.
- Database connection, repository smoke, graph checkpoint, E2E reminder, E2E read memory, E2E save note, E2E mark done, and reply-context debug checks passed.

### Restart And Final State

- Cleared project `__pycache__` directories.
- Restarted only `jobhunter-ai-v3.service`.
- Service state after restart: active.
- MainPID after restart: `85055`.
- Exact V3 poller count: `1`.
- Old V1/V2 process count: `0`.
- Running process `USE_DONNA_GRAPH`: not set.
- `.env` permissions: `0600`.
- Recent service log secret-pattern hits: `0`.
- No rollback was needed.

### Verdict

LIVE BETA DRY RUN RUNNING WITH DONNAGRAPH DISABLED

DonnaGraph was not enabled. The next step is server deterministic DonnaGraph validation without changing the running service flag.

## Server Python 3.11 Runtime Migration (2026-07-08)

Date/time: 2026-07-08 14:27 BST

### Purpose

Unblock TASK 007 by installing a stable Python 3.11+ service runtime, per user-selected unblock Option 1.

### Method

- Confirmed pre-change state without printing secrets: service active (MainPID `85055`), one V3 poller, no old V1/V2 process, `.env` at `0600`, `USE_DONNA_GRAPH` not set.
- Ubuntu Jammy's default `python3.11` was only `3.11.0~rc1`, not a stable release. Added `ppa:deadsnakes/ppa`, which provides `python3.11 3.11.15-1+jammy1` — matching the accepted local native-interrupt validation version exactly.
- Installed `python3.11 python3.11-venv python3.11-dev`. A dpkg file-overwrite conflict between the old rc1 minimal package and the new stdlib package was resolved with `apt-get install -y --fix-broken`; all `python3.11*` packages confirmed `ii` (fully configured) afterward.
- Stopped only `jobhunter-ai-v3.service` (PostgreSQL and the unrelated `patient-readmission` service were left untouched). Rebuilt `.venv` with `/usr/bin/python3.11 -m venv .venv`, reinstalled with `pip install -e ".[test]"`, ran `alembic upgrade head` (no pending revisions).
- Validation before restart: `secret_scan.py` passed; `USE_DONNA_GRAPH=false run_all_debug_checks.py` passed, confirming Python 3.11.15 and all pinned framework versions.
- Cleared `__pycache__`, restarted only `jobhunter-ai-v3.service`.

### Result

- Service active, MainPID `88881`, running interpreter `/usr/bin/python3.11` (3.11.15).
- Exactly one V3 poller; old V1/V2 process count `0`.
- `.env` permissions `0600`, unmodified.
- `USE_DONNA_GRAPH` not set in the running process.
- Recent log secret-pattern hits: `0`; clean polling startup observed.
- The fuller DonnaGraph validation suite, now exercising real native interrupts under Python 3.11, surfaced a genuine resume-state bug (`KeyError: 'user_id'` in `_context_retrieval_node` during `Command(resume=...)` for DB-backed/persistent-checkpointer scenarios). DonnaGraph was **not** enabled. Full details: `sprints/sprint_17_donna_graph_launch_readiness/TASK_007_CONTROLLED_LIVE_BETA_ENABLEMENT.md`.

### Verdict

LIVE BETA RUNNING ON PYTHON 3.11.15 WITH DONNAGRAPH DISABLED. Server runtime alignment gate is closed. DonnaGraph enablement remains blocked on a native-interrupt resume bug that must be fixed and re-validated before TASK 007 can proceed.

## Native-Interrupt Resume Bug Fix Deployment (2026-07-08, continued)

### Purpose

Fix the DonnaGraph native-interrupt resume bug found during the Python 3.11 runtime migration validation, per Sprint 17 TASK 007.

### Result

Found and fixed 4 distinct bugs in `app/graphs/donna_graph.py`, all only reachable through the native `interrupt()`/`Command(resume=...)` path (misrouted callback resume, hardcoded reminder time, stale post-tool-execution pending-workflow state, and ephemeral per-instance checkpointers breaking continuity across durable-backed harness instances). Full root-cause analysis: `sprints/sprint_17_donna_graph_launch_readiness/TASK_007_CONTROLLED_LIVE_BETA_ENABLEMENT.md`.

### Validation

- Local (Python 3.11.15, dependency-matched to server): full target DonnaGraph suite passes (acceptance 15/15, native interrupts py311 1/1 not skipped, db_tools/persistence/checkpoint_interrupts 10/10, planner/guardrails 7/7, adapter with `USE_DONNA_GRAPH=true` 8/8), plus `tests/e2e` 40/40 and `tests/agent` 23/23.
- Local (Python 3.9.6 compatibility path): same suite passes with no regression (native interrupt test correctly skips).
- 11 pre-existing, unrelated failures (`tests/presentation`, `tests/integration/test_tools_flow.py`, `tests/integration/test_telegram_transport.py`) confirmed to reproduce identically on the untouched Python 3.9 dev venv — out of scope, not touched.
- `secret_scan.py` and `run_all_debug_checks.py` (USE_DONNA_GRAPH=false) pass locally on both runtimes.
- Deployed only `app/graphs/donna_graph.py` to the server (no other files, `.env`/`.venv` preserved). Server validation (Python 3.11.15): same full DonnaGraph suite passes; `secret_scan.py` and `run_all_debug_checks.py` (USE_DONNA_GRAPH=false) pass.
- Cleared `__pycache__`, restarted only `jobhunter-ai-v3.service`. Post-restart: active, MainPID `90074`, exactly one V3 poller, `0` old V1/V2 processes, `.env` at `0600`, `USE_DONNA_GRAPH` not set, `0` secret-pattern log hits.

### Verdict

LIVE BETA RUNNING ON PYTHON 3.11.15 WITH THE NATIVE-INTERRUPT RESUME BUG FIXED AND DONNAGRAPH STILL DISABLED. TASK 007's validation gates are closed. Controlled enablement (`USE_DONNA_GRAPH=true`) has not been performed — it remains a distinct, separately-authorized next action.

## TASK 007 Controlled Live Beta Enablement (2026-07-08, continued)

### Purpose

Enable DonnaGraph for live beta in a controlled, reversible way, per explicit user authorization following the successful runtime migration and native-interrupt bug fix above.

### Pre-Change Verification

All required checks passed: service active (MainPID `90074`), exactly one V3 poller, `0` old V1/V2 processes, `.env` at `600`, `USE_DONNA_GRAPH` not set in the running process, `0` secret-pattern log hits, PostgreSQL active.

### Change

Appended `USE_DONNA_GRAPH=true` to `/home/ubuntu/JobHuntingAiSecretaryV3/.env` (key did not previously exist; file contents never printed at any point). Restored `600` permissions. Restarted only `jobhunter-ai-v3.service`.

### Post-Change Verification

- Service active, MainPID `90757` (new PID confirms restart).
- Exactly one V3 poller.
- `0` old V1/V2 processes.
- Running process `USE_DONNA_GRAPH` confirmed `true` by classification check only (never printed).
- `.env` permissions `600`.
- `0` secret-pattern log hits.
- PostgreSQL untouched.
- Clean polling startup in logs (webhook cleanup, start polling, run polling — no errors).

### Rollback (documented, not executed — enablement succeeded)

```bash
sed -i "s/^USE_DONNA_GRAPH=.*/USE_DONNA_GRAPH=false/" /home/ubuntu/JobHuntingAiSecretaryV3/.env
chmod 600 /home/ubuntu/JobHuntingAiSecretaryV3/.env
sudo systemctl restart jobhunter-ai-v3.service
```

### Real Telegram Acceptance

Not run in this step. Belongs to TASK 008.

### Verdict

**LIVE BETA RUNNING ON PYTHON 3.11.15 WITH DONNAGRAPH ENABLED (`USE_DONNA_GRAPH=true`).** This is a controlled, reversible enablement, not a launch-readiness claim. TASK 007 is complete. TASK 008 (live beta acceptance and rollback gate) has not been started.

## TASK 008 Live Beta Acceptance And Rollback Gate (2026-07-08, continued)

### Purpose

Run the live beta acceptance script against DonnaGraph-enabled Telegram runtime and verify rollback works, per explicit user authorization.

### Method

Testing used two dedicated test Telegram accounts (never the operator's personal account), driven via the Telethon Python client library — never the bot token impersonating a user. Session files were kept outside the repository, chmod 600, never committed. Both accounts were pre-authorized in `ALLOWED_TELEGRAM_USER_IDS`.

### 4 Production Bugs Found And Fixed

The first live run immediately failed systemically (every message returned a generic safe-failure error). Root-caused via a sanitized diagnostic script (all secret-pattern output filtered before viewing) and fixed in `app/graphs/donna_graph.py`:

1. **Sync/async checkpointer crash**: synchronous `graph.get_state()` calls raised `asyncio.InvalidStateError` under the real `AsyncPostgresSaver` (never caught by tests, which only use `InMemorySaver`). Fixed with `await ...aget_state(...)`.
2. **Button delivery crash**: DonnaGraph's plain-dict buttons crashed `telegram_delivery.py`'s typed-button expectation, silently dropping any response with Confirm/Cancel buttons (zero response to the user). Fixed by reusing the existing `build_interrupt_keyboard()` helper.
3. **Duplicate DB rows**: `_clarification_node` never reused `pending_id`, creating an orphaned row every time. Fixed by carrying `pending_id` forward.
4. **Callback-data truncation (launch-blocking for all real users)**: `_thread_key`'s `:` separator collided with the Telegram callback_data parser's 4-part `.split(":")`, truncating every workflow_id and breaking every live Confirm/Cancel button press in production. Fixed by switching to `_`.

Each fix was validated with the full local test suite (Python 3.11.15 and Python 3.9.6 compatibility path), the full server test suite, `secret_scan.py`, and `run_all_debug_checks.py`, deployed, and re-verified live via real Telegram round-trips before proceeding to the next fix.

### Scenario Results

Scenarios 2 (messy reminder), 3 (missing-time follow-up), 4 (confirm), 5 (duplicate confirm, idempotent), 7 (cancel), 8 (save note), 9 (read memory), 10 (list inventory), 11 (unsupported/risky) all passed cleanly with zero internal-state leaks. Scenario 1 (casual greeting) passed on a clean synthetic user but showed a documented planner-context-bias finding on the heavily-reused test account. Scenario 6 (Mark Done) was not exercised — DonnaGraph's live confirm-flow card does not yet attach reminder-action buttons (feature gap, not a regression). Full details: `sprints/sprint_17_donna_graph_launch_readiness/TASK_008_LIVE_BETA_ACCEPTANCE_AND_ROLLBACK_GATE.md`.

### Rollback Gate

Executed as an explicit verification: `USE_DONNA_GRAPH=false` → restart → verified active/one-poller/`.env` 600 → live message confirmed the default path returns a safe, non-crashing response (this same test revealed the planner-context-bias finding is present in the pre-existing default path too, not a new DonnaGraph regression) → `USE_DONNA_GRAPH=true` restored → restart → verified active/one-poller/`USE_DONNA_GRAPH=true`/`.env` 600/PostgreSQL untouched throughout. **Rollback is verified working.**

### Verdict

**LIVE BETA RUNNING ON PYTHON 3.11.15 WITH DONNAGRAPH ENABLED, 4 PRODUCTION BUGS FIXED AND VERIFIED LIVE, ROLLBACK GATE VERIFIED WORKING.** TASK 008 is complete. Launch readiness is not claimed — two non-blocking findings (planner context bias, Mark Done button gap) and 11 pre-existing unrelated test failures remain for TASK 009 to weigh.

## TASK 009 Final Launch Readiness Report (2026-07-08)

### Final Verdict

LIVE BETA READY

### Summary

Sprint 17 is complete. DonnaGraph remains live-enabled on the server with `USE_DONNA_GRAPH=true`.

Final server state checked during TASK 009:

- `jobhunter-ai-v3.service` active;
- MainPID `96857`;
- exact V3 poller count `1`;
- old V1/V2 process count `0`;
- running interpreter `/usr/bin/python3.11`;
- Python `3.11.15`;
- `.env` permissions `0600`;
- running `USE_DONNA_GRAPH=true` confirmed by classification only;
- recent service log secret-pattern hits `0`.

Final TASK 009 validation:

- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.
- `source .venv/bin/activate && python3 -m pytest tests/acceptance -q` - passed, 15 passed.
- `source .venv/bin/activate && USE_DONNA_GRAPH=true python3 -m pytest tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 8 passed.

### Why Not Launch Ready

Full `LAUNCH READY` is not claimed because the following remain open:

- planner context bias when stale pending workflow state exists;
- Mark Done / Cancel Reminder / Edit Time buttons are not yet attached to DonnaGraph's live create-reminder confirmation card;
- 11 pre-existing unrelated full-suite failures need a formal fix-or-non-blocking decision;
- dependency pinning is still needed for repeatable deployments;
- production observability/tracing guidance is not yet complete.

Full report: `docs/DONNA_FINAL_LAUNCH_READINESS_REPORT.md`.

## Final Launch Cleanup Deployment (2026-07-08)

### Verdict

LAUNCH READY

### Summary

After the `LIVE BETA READY` report, the remaining launch blockers were closed:

- fixed stale-pending planner context capture for clear casual messages;
- attached Mark Done / Edit Time / Cancel Reminder buttons to DonnaGraph-created reminder results;
- resolved the previously documented presentation/integration test failures;
- made DonnaGraph checkpoint button state JSON-safe and converted to `ButtonSpec` only at the Telegram presentation boundary;
- captured validated production dependency versions in `constraints/production.txt`;
- added `docs/OBSERVABILITY_RUNBOOK.md`.

### Validation

- Local `python3 -m pytest -q` - passed, 236 passed, 7 skipped.
- Local `python3 scripts/run_all_debug_checks.py` - passed.
- Local `python3 scripts/secret_scan.py` - passed.
- Server install with `python -m pip install -c constraints/production.txt -e ".[test]"` - passed.
- Server `python scripts/run_all_debug_checks.py` - passed.
- Server focused native/DonnaGraph/presentation suites - passed.
- Server `python -m pytest -q` with live `USE_DONNA_GRAPH=true` environment - passed, 238 passed, 5 skipped.
- Service restarted after validation; active MainPID `99328`, one V3 poller, old V1/V2 count `0`, `.env` `0600`, secret log hits `0`, recent errors `0`, recent ButtonSpec checkpoint warnings `0`.
- Live Telethon smoke passed: casual greeting, messy reminder, time follow-up, Confirm, Mark Done, save note, read memory, and risky refusal.

### Final State

DonnaGraph remains enabled on the live server. PostgreSQL data was left untouched. No secrets were printed. Rollback remains one protected `.env` flag edit plus one service restart away.
