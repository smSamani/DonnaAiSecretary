# TASK 059 — Health Checks

## Objective

Add health/debug checks for local and production readiness.

## Depends On

- DB config/session exists.
- Agent exists.
- Graph checkpoint setup exists.

## Allowed Files

```text
app/main.py
app/health.py
scripts/debug_db_connection.py
scripts/debug_agent_route.py
scripts/debug_graph_checkpoint.py
tests/test_health.py
docs/HEALTH_CHECKS.md
```

## Forbidden Files / Actions

Do not:

- expose secrets;
- expose internal state payloads;
- make health endpoint mutate business data;
- add V1 fallback.

## Required Checks

Implement or document:

```text
/health
DB connectivity check
agent route smoke check
graph checkpoint smoke check
dependency version check
```

## `/health` Response

Should be minimal and safe:

```json
{
  "status": "ok",
  "service": "jobhunting-ai-secretary-v3"
}
```

Do not include secrets, DB URLs, tokens, or full config.

## Acceptance Criteria

- health module imports;
- test health response;
- debug scripts exist;
- no secrets in output.

## Required Checks

```bash
python -m compileall app scripts
pytest tests/test_health.py
```

## Handoff Update Required

Set next task to:

```text
TASK_060_LOCAL_RUNBOOK.md
```
