# TASK 005 - Server Dry-Run Deployment With DonnaGraph Disabled

## Status

Completed.

## Goal

Deploy the latest V3 launch-readiness code to the server with `USE_DONNA_GRAPH=false`, run server validation, and prove the existing live beta behavior remains safe.

This is a dry-run deployment, not DonnaGraph live enablement.

## Mandatory Pre-Implementation Web Research

Before making deployment decisions, the AI must perform real-time web review of the latest official LangChain/LangGraph documentation.

Required official references:

- `https://docs.langchain.com/oss/python/langgraph/deployment`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langchain/agents`

If a URL has moved, use the official docs index to find the current equivalent.

The AI must record reviewed URLs and findings before touching the server.

Reviewed on 2026-07-08 14:41 BST:

- Requested `https://docs.langchain.com/oss/python/langgraph/deployment`; current official page resolved through the docs navigation to `https://docs.langchain.com/oss/python/langgraph/deploy`.
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langchain/agents`

Key findings:

- Official LangGraph deployment docs now use `/deploy` and describe managed production deployment through LangSmith Cloud, with persistent state and background execution handled by the platform.
- For this self-managed systemd deployment, the project must keep its own operational safety gates: one poller, protected environment file, local/server validation, and explicit rollback.
- LangGraph persistence docs require durable checkpointers for production continuity; `MemorySaver`/`InMemorySaver` do not survive process restarts.
- Agent docs define the harness as the owner of model context, tools, middleware, checkpointer/thread config, and guardrails. Telegram must remain transport-only.

## Server Safety Rules

- Do not print secrets.
- Do not print `.env`.
- Do not overwrite `.env`.
- Do not delete PostgreSQL data.
- Do not restore V1/V2.
- Do not run unsafe `rsync --relative ... ./`.
- Use full sync with explicit excludes or scoped sync without trailing `./`.
- Keep one Telegram poller only.
- Keep `USE_DONNA_GRAPH=false`.

## Work Required

1. Confirm local checks pass. Completed.
2. Deploy code safely to `/home/ubuntu/JobHuntingAiSecretaryV3`. Completed with full rsync and explicit excludes; no `--relative`.
3. Preserve server `.env`. Completed; `.env` remained present with `0600`.
4. Install/update dependencies in the chosen server venv. Completed with `pip install -e ".[test]"`.
5. Run migrations if needed. Completed with `alembic upgrade head`.
6. Run server `secret_scan.py`. Passed.
7. Run server `run_all_debug_checks.py`. Passed with `USE_DONNA_GRAPH=false`.
8. Restart service only if validation passes and only with DonnaGraph disabled. Completed.
9. Verify one poller and no V1/V2 runtime. Completed.
10. Update deployment report. Completed.

## Acceptance Criteria

- Server validation passes. Passed.
- Service runs with DonnaGraph disabled. Passed; running process has `USE_DONNA_GRAPH` not set.
- Existing live beta behavior remains safe. Passed via server debug suite.
- No secrets exposed. Passed; `.env` was not printed and recent log secret-pattern hits were `0`.
- Rollback not needed. Passed.

## Validation

Local:

```bash
source .venv/bin/activate && python3 scripts/run_all_debug_checks.py
source .venv/bin/activate && python3 scripts/secret_scan.py
```

Server:

```bash
python3 scripts/secret_scan.py
python3 scripts/run_all_debug_checks.py
systemctl status jobhunter-ai-v3.service --no-pager
```

Results on 2026-07-08:

Local:

- `source .venv/bin/activate && python3 -m pytest tests/agent tests/e2e/test_jobhunter_agent_donna_graph_adapter.py -q` - passed, 31 passed.
- `source .venv/bin/activate && python3 -m pytest tests/transport -q` - passed, 23 passed.
- `source .venv/bin/activate && python3 scripts/secret_scan.py` - passed.
- `source .venv/bin/activate && python3 scripts/run_all_debug_checks.py` - passed.

Server:

- Server `.env` preserved; permissions remained `0600`.
- `python -m pip install -e ".[test]"` - completed.
- `alembic upgrade head` - completed.
- `python3 scripts/secret_scan.py` - passed.
- `USE_DONNA_GRAPH=false python3 scripts/run_all_debug_checks.py` - passed.
- Restarted only `jobhunter-ai-v3.service`.
- Service active after restart.
- MainPID after restart: `85055`.
- V3 poller count: `1`.
- Old V1/V2 process count: `0`.
- Running process `USE_DONNA_GRAPH`: not set.
- Recent log secret-pattern hits: `0`.

## Deployment Notes

- The first rsync command failed before connecting because of SSH key path quoting. No server files were touched by that failed command.
- Successful deployment used full project sync with explicit excludes and no `--relative`.
- DonnaGraph was not enabled.
- Server runtime still uses Python `3.10.12`; accepted local native interrupt validation remains Python `3.11.15`.
- Server dependencies are currently newer than the local pinned/validated package set because `pyproject.toml` has broad unpinned dependencies.

## Files Updated

- `docs/LIVE_BETA_DEPLOYMENT_REPORT.md`
- `sprints/sprint_17_donna_graph_launch_readiness/TASK_005_SERVER_DRY_RUN_DONNAGRAPH_DISABLED.md`
- `sprints/sprint_17_donna_graph_launch_readiness/STATUS.md`
- `sprints/sprint_17_donna_graph_launch_readiness/HANDOFF.md`
- `sprints/CURRENT_TASK.md`

## Stop Condition

Completed after dry-run deployment report. DonnaGraph was not enabled.
