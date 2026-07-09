# Production Runbook

This guide covers operational best practices and runbook procedures for deploying the JobHuntingAiSecretary V3 (Ai Secretary) to a production environment.

## Deployment Overview

The V3 architecture consists of a stateless Telegram bot polling application backed by a stateful PostgreSQL database and LangGraph checkpointer. The application code expects all configurations to be supplied via Environment Variables.

Launch runtime baseline:

- Python `3.11.x` is required for the validated DonnaGraph native interrupt/resume path.
- Install production dependencies with the checked-in constraints file:

```bash
python -m pip install -c constraints/production.txt -e ".[test]"
```

Do not deploy from an unbounded dependency resolution unless a new validation report records the exact resolved versions and test results.

## Environment Variables

All settings are configured via environment variables. See [RUNTIME_CONFIGURATION.md](./RUNTIME_CONFIGURATION.md) for details. In production:
- Ensure `ENVIRONMENT=production`.
- Keep the actual `.env` file or secrets manager out of source control.

## One Poller Rule

**CRITICAL:** Only one instance of the bot may run in polling mode for a given Telegram Bot Token at any time. Running multiple pollers with the same token can cause update conflicts, skipped messages, duplicate handling, and corrupted workflow state.

Before starting production polling:
1. Confirm no other process, systemd service, container, or local terminal is polling with the same token.
2. Stop the old poller before starting the new one.
3. Do not run local real-Telegram tests against the same token while production polling is active.

If scaling is needed, transition the transport layer from polling to webhooks. Do not run webhook delivery and polling for the same token at the same time.

The runtime performs explicit webhook cleanup with `delete_webhook(drop_pending_updates=True)` before polling starts. This is intentional for polling deployments and should not be used while a webhook deployment is meant to receive updates.

## Secret Handling

- Use a secure environment variable manager (e.g. AWS Secrets Manager, GitHub Secrets, Docker Swarm Secrets).
- The application automatically redacts common secrets (like the bot token) from its internal logs.
- Never hardcode the database URL or the token in any configuration file or deployment script.
- Startup logs must describe state only in non-secret terms, such as polling mode and allowed-user count. They must not print Telegram tokens, Gemini keys, database URLs, passwords, or raw `.env` values.
- Handler errors are returned to users as safe generic messages and logged without raw exception text.

## Database Migration Process

Migrations are managed via Alembic.
1. Make sure to back up the database before running migrations.
2. In production, run migrations explicitly before starting the service:
```bash
alembic upgrade head
```

## Starting/Stopping Service

To start the service (typically wrapped in a Systemd service or Docker entrypoint):
```bash
python3 -m app.main
```
To stop a systemd service safely:
```bash
sudo systemctl stop jobhunter-ai-v3.service
```

To start it again:
```bash
sudo systemctl start jobhunter-ai-v3.service
```

To inspect status without printing secrets:
```bash
sudo systemctl status jobhunter-ai-v3.service --no-pager
```

To stop a foreground process, send `SIGTERM` or press `Ctrl+C`. The runtime should halt polling, close the Telegram bot session, close the LangGraph checkpoint saver context, and dispose its owned SQLAlchemy engine.

Never stop or disable unrelated services while validating this bot.

## Access Control

`ALLOWED_TELEGRAM_USER_IDS` is required in production and must contain at least one valid numeric Telegram user ID.

Unauthorized Telegram users are rejected at the transport layer before `JobHunterAgent` is called. Unauthorized messages must not execute tools, enter workflows, or perform database writes.

## Runtime Guards

- Per-message agent execution is wrapped in a conservative timeout. The default is 30 seconds and can be overridden with `TELEGRAM_AGENT_TIMEOUT_SECONDS`.
- Timeouts return a safe user-facing message and do not expose internals.
- Handler exceptions are caught where possible and converted into safe failure responses.
- One bad message should not crash the polling process.

## DonnaGraph Feature Flag Rollout

DonnaGraph is controlled by `USE_DONNA_GRAPH` and must remain disabled unless the current sprint task explicitly authorizes enabling it.

Safe defaults:

- `USE_DONNA_GRAPH=false` keeps live Telegram on the existing `JobHunterAgent` path.
- The application must create one process-level LangGraph checkpointer and pass it into `JobHunterAgent`; when DonnaGraph is enabled, the adapter passes that same checkpointer into DonnaGraph.
- Telegram handlers remain transport-only. They may build `AgentRequest` objects, enforce authorization and timeout guards, and deliver `AgentResult` responses. They must not perform business DB writes.
- DonnaGraph tool execution remains allowlisted. Do not add dynamic tool invention or an unbounded ReAct loop.

Before enabling `USE_DONNA_GRAPH=true` on the live beta service:

1. Confirm the server runtime matches the validated DonnaGraph runtime path.
2. Run server validation with `USE_DONNA_GRAPH=false`.
3. Run deterministic server DonnaGraph tests without changing the running service flag.
4. Confirm exactly one `jobhunter-ai-v3.service` poller is active.
5. Confirm no old V1/V2 job runtime is active.
6. Confirm logs and responses contain no secrets or internal graph state.

Rollback:

1. Set `USE_DONNA_GRAPH=false` in the protected service environment.
2. Restart only `jobhunter-ai-v3.service`.
3. Verify the service is active, exactly one poller is running, and the default `JobHunterAgent` path responds.
4. Do not restore V1/V2 code as a fallback.

## Logging

- The application uses Python's standard `logging` module.
- Set `LOG_LEVEL=INFO` or `LOG_LEVEL=WARNING` for production to avoid excessive disk I/O.
- Standard output streams are used. Ensure your container/supervisor captures `stdout`/`stderr` into a log aggregation system.
- Follow [OBSERVABILITY_RUNBOOK.md](./OBSERVABILITY_RUNBOOK.md) after every launch-critical deploy, restart, or live acceptance gate.

## Health Checks

A health status payload can be generated via `app.health.get_health_status()`. 
If deploying alongside an HTTP service layer, expose this at `/health`. 
For internal health checks, you may verify process liveness and PostgreSQL connectivity. Refer to [HEALTH_CHECKS.md](./HEALTH_CHECKS.md) for details.

## Restart Strategy

- Use a process supervisor (e.g., Docker restart policy `always` or Systemd `Restart=on-failure`).
- In case of a database disconnect, the app may crash; the supervisor should automatically restart the process, allowing it to reconnect.

## Backup Reminder

Always ensure the PostgreSQL database is backed up regularly. The business state (applications, notes, reminders) is entirely stored here. Refer to the Backup and Recovery Notes for detailed procedures.

## Rollback Plan (Without V1 Fallback)

If a deployment fails or introduces a critical bug:
1. **Revert the code:** Deploy the previous stable Docker image or git commit.
2. **Revert migrations (if necessary):** Run `alembic downgrade <target_revision>`.
3. **DO NOT fallback to V1.** The V1 architecture is obsolete and unsupported. If a rollback is impossible, disable the bot (shut down the service) and display a maintenance message until the V3 bug is fixed.

## Common Failures

- **Telegram API timeouts:** Usually transient. The poller will automatically back off and retry.
- **Database Connection Pool Exhaustion:** Check if transactions are hung. Restart the service if necessary.
- **Agent Context Corrupted:** Clear the LangGraph checkpoint for the specific thread if it enters an unrecoverable state, allowing the user to start a fresh interaction.
- **Conflict / duplicate poller errors:** Another process is likely polling with the same Telegram token. Stop the duplicate poller. Do not delete deployments or firewall/security configuration while investigating.

## Proactive Reminder Delivery Worker (Sprint 18 / TASK 001)

The app now runs a background reminder-delivery worker alongside the poller. Operational notes:

- **One poller invariant preserved.** The worker calls `bot.send_message` only; it never calls
  `start_polling`. After deploy, confirm exactly one poller: `pgrep -af app.main` shows a single
  process. The worker is a task inside that process, not a second process.
- **Deploy step:** run `alembic upgrade head` to add `reminders.delivered_at` before starting
  the new code. Then restart `jobhunter-ai-v3.service` only.
- **Enable/disable:** `REMINDER_WORKER_ENABLED` (default `true`). To stop proactive sends
  without a code change, set it `false` in `.env` and restart the service.
- **Tuning:** `REMINDER_WORKER_INTERVAL_SECONDS` (default 60) and `REMINDER_WORKER_BATCH_SIZE`
  (default 20). Startup logs one line: `Reminder delivery worker started (interval=..., batch=...)`.
- **Failure behavior:** a failed send leaves `delivered_at` NULL and retries next tick; one bad
  reminder never blocks the rest of the batch. Nothing is deleted or mutated except the delivery
  marker.
- **Verify a delivery:** create a reminder due in the past for a test chat and watch for the
  pushed card within one interval; the reminder's `delivered_at` becomes non-NULL exactly once.

## Bounded Donna Agent (Sprint 18 / TASK 005)

The bounded tool-calling agent is controlled by `USE_DONNA_AGENT` and only runs inside the
DonnaGraph path. Safe rollout order:

1. Keep `USE_DONNA_GRAPH=true`.
2. Set `USE_DONNA_AGENT=true`.
3. Restart only `jobhunter-ai-v3.service`.
4. Confirm exactly one poller is active.
5. Test a read-only turn, then a write turn that produces Confirm/Cancel buttons.
6. Confirm approval callbacks work; callback data must be `agent:int:*` and no thread id may
   contain `:`.

Rollback is immediate: set `USE_DONNA_AGENT=false` and restart. The old DonnaGraph router path
is still present and no migration is tied to this flag. For a larger rollback, set
`USE_DONNA_GRAPH=false`.
