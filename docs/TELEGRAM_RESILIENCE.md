# Telegram Resilience

## One Poller Rule

- Aiogram handles long-polling gracefully, but running multiple instances of the bot with polling will cause conflict errors (`Conflict: terminated by other getUpdates request`).
- **You MUST ensure only one single process is running the Telegram bot polling at any given time.** Do not run the bot on multiple servers simultaneously unless using Webhooks.
- Do not run duplicate pollers.

## Safe Error Sanitization

- The Telegram bot must never leak stack traces to the end user.
- Any exception must be caught and logged safely.
