# DonnaGraph Observability Runbook

## Purpose

DonnaGraph launch readiness requires more than passing tests. Operators must be able to inspect live agent behavior without exposing secrets or internal state to users.

## Current Launch Baseline

- Runtime logs are managed by `jobhunter-ai-v3.service`.
- Application logs must not include Telegram tokens, Gemini keys, database URLs, passwords, or full `.env` contents.
- Live checks must inspect sanitized service logs only.
- LangSmith tracing is optional by project tech-stack policy, but official LangChain/LangGraph guidance recommends tracing agent runs for production debugging and behavior review.

## Required Log Checks

Run after every deploy, restart, or launch-critical fix:

```bash
journalctl -u jobhunter-ai-v3.service -n 160 --no-pager
```

Confirm:

- service startup is clean;
- exactly one polling runtime is active;
- no stack traces repeat after normal messages;
- no user-facing raw internal states appear in logs;
- no secret-like values appear.

Use secret-pattern checks without printing secret values:

```bash
journalctl -u jobhunter-ai-v3.service -n 300 --no-pager \
  | grep -Ei "telegram_bot_token|gemini_api_key|database_url|password|BEGIN .*KEY|[0-9]{8,}:[A-Za-z0-9_-]{20,}" || true
```

Expected result: no matches.

## Agent Behavior Review

For every live beta or launch gate, record sanitized outcomes for:

- casual conversation;
- messy Finglish/Persian reminder normalization;
- missing-time follow-up resume;
- confirmation and duplicate confirmation;
- reminder action buttons;
- save note;
- read memory;
- list inventory;
- unsupported/risky request refusal.

Do not record private user content beyond the minimum sanitized phrase needed to diagnose behavior.

## Optional LangSmith Tracing

If LangSmith is enabled later, use environment variables only through the protected server `.env`; never put keys in systemd `ExecStart` or shell history.

Suggested operational policy:

- enable tracing first in beta only;
- review traces for planner decision, tool boundary, interrupt/resume continuity, and final response safety;
- disable or redact sensitive fields before broader production use if traces contain private job-search data.

## Launch Criteria

DonnaGraph can be considered launch-ready only when:

- local and server validation pass;
- live Telegram acceptance passes;
- rollback is documented and tested;
- service logs show no secrets;
- launch report records any residual known limitations honestly.
