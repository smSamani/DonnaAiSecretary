# TASK 002 - Live Beta Deployment

## Status

Complete with partial live validation.

## Goal

Deploy clean V3 to the Ubuntu server as a live beta runtime.

## Completed

- Confirmed local readiness checks passed.
- Deployed clean V3 code to `/home/ubuntu/JobHuntingAiSecretaryV3`.
- Created protected server `.env` without printing secrets.
- Created a fresh server virtualenv and installed dependencies.
- Added missing dependencies:
  - `python-dateutil`
  - `aiosqlite`
- Created a dedicated non-destructive V3 PostgreSQL database/user:
  - database: `jobhunter_v3`
  - user: `jobhunter_v3`
- Enabled PostgreSQL `vector` extension for the V3 database.
- Ran `alembic upgrade head` successfully.
- Ran server-side checks successfully:
  - secret scan;
  - dependency/version check;
  - DB connection check;
  - LangGraph checkpoint check;
  - repository smoke check;
  - full debug check suite.
- Fixed repeated repository smoke checks by making the smoke idempotency key unique per run.
- Created and started V3-only systemd service:
  - `jobhunter-ai-v3.service`
- Verified:
  - old `jobhunter-ai.service` is absent;
  - no old V1/V2 job-hunting process is running;
  - only one V3 poller process is running;
  - service logs show polling startup without secrets;
  - deployed Telegram delivery debug succeeds.

## Verdict

LIVE BETA PARTIALLY RUNNING

## Not Fully Validated

- Allowed-user conversational Telegram response.
- Unauthorized-user rejection with a real unauthorized Telegram account.
- Live Telegram save-note flow.
- Live Telegram read-memory flow.
- Live Telegram create-reminder flow.
- Live Telegram mark-done callback flow.

These require real Telegram interaction while the V3 poller is running.

## Next Step

Run controlled live Telegram beta interaction tests from the allowed user account.
