# Health Checks

This document outlines the health checks and debug scripts available for JobHuntingAiSecretary V3.

## /health Output

The application provides a generic `get_health_status()` function in `app/health.py` designed to be exposed by any HTTP or transport layer (e.g. FastAPI if added later, or queried via internal polling).

It returns a strict JSON payload:
```json
{
  "status": "ok",
  "service": "jobhunting-ai-secretary-v3"
}
```
It deliberately strips any environment, secret, or connectivity details from the payload to prevent information disclosure in production.

## Debug Scripts

The repository contains a suite of debug scripts in `scripts/` to verify health without mutating production business data:

- `debug_db_connection.py`: Verifies `SQLAlchemy` can connect to `DATABASE_URL`.
- `debug_db_models.py`: Checks that `SQLAlchemy` models can be instantiated safely.
- `debug_graph_checkpoint.py`: Confirms that `langgraph` checkpointer can connect to the checkpoint database and save state.
- `debug_agent_route.py`: Smoke tests that the central `JobHunterAgent` can parse and route an `AgentRequest`.
- `secret_scan.py`: Validates that no raw credentials or tokens are committed in code.
- `run_all_debug_checks.py`: Aggregates and runs all available checks locally.
