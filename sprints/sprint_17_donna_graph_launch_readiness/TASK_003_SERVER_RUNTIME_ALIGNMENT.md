# TASK 003 - Server Runtime Alignment

## Status

Completed on 2026-07-08.

## Official Docs Review

Reviewed on 2026-07-08:

- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langchain/agents`

The task file also requested `https://docs.langchain.com/oss/python/langgraph/deployment`, but that page was not available at the expected URL. The current official persistence and interrupts pages were used for runtime requirements.

Key findings:

- Native LangGraph interrupt/resume requires a checkpointer and stable `configurable.thread_id`.
- Production interrupt/resume should use durable persistence.
- `InMemorySaver` / `MemorySaver` are not restart-safe.
- Runtime must be able to execute the validated interrupt/resume path.

## Goal

Align the Ubuntu server runtime with the validated DonnaGraph launch path before any live DonnaGraph enablement.

TASK 001 validated native interrupts under Python 3.11. The server runtime must be inspected and, if necessary, prepared for Python 3.11+ without breaking the existing live beta service.

## Mandatory Pre-Implementation Web Research

Before making implementation decisions or writing code, the AI must perform real-time web review of the latest official LangChain/LangGraph documentation.

Required official references:

- `https://docs.langchain.com/oss/python/langgraph/deployment`
- `https://docs.langchain.com/oss/python/langgraph/persistence`
- `https://docs.langchain.com/oss/python/langgraph/interrupts`
- `https://docs.langchain.com/oss/python/langchain/agents`

If a URL has moved, use the official LangChain/LangGraph docs index to find the current equivalent.

The AI must record reviewed URLs and findings before touching the server.

## Server Scope

Server:

- Host: `<SERVER_IP>`
- User: `ubuntu`
- SSH key: `<SSH_KEY_PATH>`

## Safety Rules

- Do not delete files.
- Do not delete PostgreSQL data.
- Do not print secrets.
- Do not print `.env`.
- Do not stop the live service unless explicitly required by this task.
- Do not enable DonnaGraph.
- Do not change firewall/security groups.
- Do not touch unrelated services.

## Work Required

1. Inspect current server Python versions.
2. Inspect current V3 venv Python version.
3. Inspect installed project dependency versions without printing secrets.
4. Decide whether server needs a Python 3.11 venv.
5. If creating a new venv, keep it inside the V3 project path and do not delete the old one until explicitly safe.
6. Document exact runtime path chosen for launch.
7. Do not restart service unless this task explicitly concludes it is safe and necessary.

## Work Completed

- Inspected server runtime safely without printing secrets.
- Confirmed live service is active.
- Confirmed current V3 service venv uses Python 3.10.12.
- Confirmed server system Python:
  - `/usr/bin/python3` -> Python 3.10.12
  - `/usr/bin/python3.10` -> Python 3.10.12
  - `/usr/bin/python3.11` -> Python 3.11.0rc1
- Confirmed Ubuntu package candidate for `python3.11` / `python3.11-venv` is also `3.11.0~rc1-1~22.04`.
- Confirmed no user-space Python manager is installed (`uv`, `pyenv`, `mise`, `asdf`, `conda`, `micromamba` missing).
- Confirmed server `.env` exists with `0600` permissions.
- Confirmed `USE_DONNA_GRAPH` is not set in server `.env`.
- Confirmed currently running V3 service is still using the existing default runtime path.
- Confirmed exactly one `jobhunter-ai-v3.service` is running.

## Runtime Alignment Result

Server runtime is not aligned with the validated DonnaGraph native-interrupt launch path yet.

Reason:

- Local accepted validation used Python 3.11.15.
- Server service currently runs Python 3.10.12.
- Server `python3.11` is an Ubuntu Jammy release candidate build (`3.11.0rc1`), not a stable Python 3.11 release.

## Launch Impact

Existing live beta can continue on the current default runtime path.

DonnaGraph live launch should not be enabled on this server until one of these is true:

1. A stable Python 3.11+ runtime is installed and used by the service venv; or
2. The project explicitly accepts and validates the Python 3.10 compatibility path for DonnaGraph live beta.

## Acceptance Criteria

- Server Python/runtime state is known.
- Launch runtime path is documented.
- No secrets exposed.
- Existing live beta service remains safe.
- DonnaGraph remains disabled.

Acceptance criteria met, with the runtime alignment blocker documented.

## Validation

Server commands must be sanitized. Local docs must be updated after inspection.

Run locally after any docs/code changes:

```bash
source .venv/bin/activate && python3 scripts/secret_scan.py
```

## Stop Condition

Stop after server runtime alignment is documented. Do not deploy DonnaGraph.

## Validation Result

- Safe server runtime inspection completed.
- No secrets or `.env` values printed.
- No service restart performed.
- No deployment performed.
- Local `source .venv/bin/activate && python3 scripts/secret_scan.py` already passed during TASK 002 after local changes.
