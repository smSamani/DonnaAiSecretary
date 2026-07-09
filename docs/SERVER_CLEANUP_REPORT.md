# Server Cleanup Report

Date/time: 2026-07-07 07:10 BST
Server: `<SERVER_IP>`
User: `ubuntu`
Scope: Live Beta cleanup for Ai Secretary / JobHuntingAiSecretary V3

## What Was Found

Initial inventory found two job-hunting project folders in `/home/ubuntu`:

- `/home/ubuntu/JobHuntingAi`
- `/home/ubuntu/JobHuntingAiSecretary`

Initial inventory also found one running project service:

- `jobhunter-ai.service`
- Process: `/home/ubuntu/JobHuntingAiSecretary/.venv/bin/python -m app.main`
- Service working directory: `/home/ubuntu/JobHuntingAiSecretary`

Docker had no listed containers. Crontab had no entries.

Unrelated services/processes were also present and left untouched:

- PostgreSQL 14 cluster
- `/opt/patient-readmission` uvicorn process
- system Ubuntu services such as `networkd-dispatcher`, unattended upgrades, and snap services

## Classification

### Definitely V3

None found on the server.

No folder matching the local V3 layout was present after inspection. Expected V3 candidates such as `~/AiSecretaryV3`, `~/Ai Secretary`, or `~/JobHuntingAiSecretaryV3` were not found.

### Definitely V1/V2

- `/home/ubuntu/JobHuntingAi`
  - Older Telegram assistant deployment.
  - Contains older runtime layout such as `app/agents`, `app/telegram`, `app/scheduler`, and voice/storage artifacts.

- `/home/ubuntu/JobHuntingAiSecretary`
  - README explicitly identified it as `v2 beta / LangGraph candidate`.
  - README and architecture audit explicitly referenced a `v1 fallback`.
  - Runtime layout used older modules such as `app/agents`, `app/telegram`, and singular `app/graph`.
  - The active `jobhunter-ai.service` pointed to this folder.

- `/etc/systemd/system/jobhunter-ai.service`
  - Old service pointing to `/home/ubuntu/JobHuntingAiSecretary`.

- `/home/ubuntu/jobhunter-ai.service.backup.v1`
  - Old project service backup.

- `/home/ubuntu/ai-router-before-env-keys-20260705-070526.py`
  - Old project runtime artifact.

### Unknown

No unknown job-hunting runtime was found after cleanup.

Unrelated or non-project items left untouched:

- `/home/ubuntu/deploy-backups`
  - Contains CV-site backup archives, not this bot project.
- `/home/ubuntu/site-backups`
  - Root-owned site backups, not classified as this bot project.
- `/home/ubuntu/patient-readmission-env-before-gemini-20260705-070143.env`
  - Appears related to the separate patient-readmission service.
- `/opt/patient-readmission`
  - Separate running uvicorn app.
- PostgreSQL data and services.
- SSH configuration and keys.

## What Was Stopped/Disabled

Stopped and disabled only the old V1/V2 project service:

- `jobhunter-ai.service`

Post-cleanup state:

- `systemctl is-active jobhunter-ai.service` returned inactive before unit removal.
- `systemctl is-enabled jobhunter-ai.service` returned disabled before unit removal.

## What Was Archived

Created archive before deletion:

- `/home/ubuntu/server_cleanup_archive/v1_v2_backup_20260707_060854.tar.gz`
- Size: approximately `197M`

Archive included:

- `/home/ubuntu/JobHuntingAi`
- `/home/ubuntu/JobHuntingAiSecretary`
- `/home/ubuntu/jobhunter-ai.service.backup.v1`
- `/home/ubuntu/ai-router-before-env-keys-20260705-070526.py`
- `/etc/systemd/system/jobhunter-ai.service`

No `.env` values were printed during inventory or archive.

## What Was Deleted

After archive completed successfully, deleted only the classified old V1/V2 items:

- `/home/ubuntu/JobHuntingAi`
- `/home/ubuntu/JobHuntingAiSecretary`
- `/home/ubuntu/jobhunter-ai.service.backup.v1`
- `/home/ubuntu/ai-router-before-env-keys-20260705-070526.py`
- `/etc/systemd/system/jobhunter-ai.service`

Ran `sudo systemctl daemon-reload` after removing the old unit file.

## What Was Left Untouched

- PostgreSQL service and data.
- `/opt/patient-readmission` and its running process.
- `/home/ubuntu/deploy-backups`.
- `/home/ubuntu/site-backups`.
- `/home/ubuntu/patient-readmission-env-before-gemini-20260705-070143.env`.
- SSH files.
- Firewall/security groups.
- Any unrelated system services.

## Final Server State

Final verification found:

- No `JobHuntingAi` or `JobHuntingAiSecretary` folder under `/home/ubuntu`.
- No running V1/V2 job-hunting process.
- No running `jobhunter-ai.service`.
- No matching Docker containers.
- Archive present at `/home/ubuntu/server_cleanup_archive/v1_v2_backup_20260707_060854.tar.gz`.

Remaining matching service output only included PostgreSQL and unrelated system services.

## V3 Operational State

V3 is not currently deployed or running on the server.

Cleanup is complete, but live beta deployment remains the next step. Do not claim V3 is operational until the clean V3 code is deployed, configured, migrated, started, and tested.

## Next Step For V3 Deployment / Live Beta

Deploy the clean local V3 project to a new server path such as:

- `/home/ubuntu/JobHuntingAiSecretaryV3`

Then:

1. Install dependencies in a clean virtual environment.
2. Configure production `.env` without printing secrets.
3. Run Alembic migrations against the intended database.
4. Create a new V3-only systemd service.
5. Start exactly one poller for the beta Telegram token.
6. Run controlled live beta smoke tests.
