# TASK 001 - Server Cleanup Old Runtimes

## Status

Complete.

## Goal

Clean the Ubuntu server so old V1/V2 deployments are removed or archived, leaving the server ready for clean V3 live beta deployment.

## Completed

- Ran bounded server inventory.
- Classified old V1/V2 project folders and service before deletion.
- Stopped and disabled the old V1/V2 `jobhunter-ai.service`.
- Archived old V1/V2 project folders and service artifacts.
- Deleted only archived, classified old V1/V2 items.
- Removed old systemd service unit and reloaded systemd.
- Verified no V1/V2 job-hunting process/service/container remains.
- Created local cleanup report.

## Archive

- `/home/ubuntu/server_cleanup_archive/v1_v2_backup_20260707_060854.tar.gz`

## Deleted

- `/home/ubuntu/JobHuntingAi`
- `/home/ubuntu/JobHuntingAiSecretary`
- `/home/ubuntu/jobhunter-ai.service.backup.v1`
- `/home/ubuntu/ai-router-before-env-keys-20260705-070526.py`
- `/etc/systemd/system/jobhunter-ai.service`

## Left Untouched

- PostgreSQL and data.
- Unrelated patient-readmission service.
- CV/site backups.
- SSH files.
- Firewall/security groups.
- Unknown or unrelated folders.

## Next Step

Deploy clean V3. V3 is not currently operational on the server.
