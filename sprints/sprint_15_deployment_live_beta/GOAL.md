# Sprint 15 - Deployment Live Beta

## Goal

Prepare and deploy the clean V3 runtime for controlled live beta testing.

## Scope

- Clean old V1/V2 deployments from the Ubuntu server.
- Preserve archives before deletion.
- Deploy only clean V3 runtime.
- Configure one Telegram poller for the beta token.
- Run controlled live beta smoke tests.
- Keep PostgreSQL data and unrelated services untouched unless explicitly instructed.

## Current State

Server cleanup is complete. V3 is not yet deployed or running on the server.

## Next Step

Deploy clean V3 to a new server path and configure a V3-only systemd service.
