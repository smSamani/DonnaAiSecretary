# Donna AI Secretary

<p align="center">
  <img src="docs/assets/donna-banner.png" alt="Donna AI Secretary" width="100%">
</p>

[![Release](https://img.shields.io/badge/release-v2.0.1-8b5cf6)](https://github.com/smSamani/DonnaAiSecretary/releases)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)
![Tests](https://img.shields.io/badge/offline%20tests-165%20passing-15803d)
![License](https://img.shields.io/badge/license-PolyForm%20Noncommercial-blue)

Donna is a personal AI secretary for Telegram. It keeps your job-search notes, follow-ups, tasks and reminders connected, remembers earlier conversations, and asks before changing important records. Unlike a chat interface that loses track of details between messages, Donna keeps structured state alongside the conversation.

## What's new in v2.0.1

- Bulk cancellation: explicit English and colloquial Persian requests to clear all active reminders now stage a single review card, with the existing destructive-action confirmation flow. Completed history and unscheduled drafts are preserved.
- Optional Gemini voice transcription: Telegram OGG voice notes are converted locally to bounded mono MP3 and transcribed using the configured Gemini model. Enable only when you consent to sending audio to your model provider.
- Verification: 165 offline tests passed; a synthetic English voice note was successfully transcribed through the Gemini API on the deployment server. Live Persian voice quality is not yet independently verified.

## What's new in v2.0.0

This is a ground-up rebuild of the original Donna, with the same purpose but a new runtime and storage architecture.

- **Agent runtime:** Replaced LangGraph orchestration with the OpenAI Agents SDK, bounded tool calls, provider-aware settings, and typed action proposals.
- **Multi-task conversations:** Extract multiple independent reminders from one message; preserve separate task identities and request missing dates or times without discarding the other tasks.
- **Agenda and scheduling:** Query confirmed, tentative, unfinished and historical reminders separately, using local dates and explicit time periods. Warn about nearby reminders and suggest another time without silently changing the requested time.
- **Conversation memory:** Search earlier raw messages with source timestamps, speaker and date filters, neighboring context, and optional semantic retrieval.
- **Grounded retrieval:** Exact names and aliases, normalized lexical search, optional vector retrieval, rank fusion, incremental indexing and clarification for ambiguous cases.
- **Linked context:** Build a bounded knowledge-graph-like view of cases, contacts, events and commitments from actual database records, without inventing relationships.
- **Telegram interaction:** Durable message deduplication, per-chat batching, reply anchoring, editable approval cards and model-generated choice prompts with server-validated callback buttons.
- **Reminders:** Direct Done action, snooze and dismiss; bounded repeat notifications, leased background delivery and one active notification card.
- **Safety and cost controls:** Scope isolation, transactional changes, explicit approval, second confirmation for destructive actions, configurable provider and API spending guard.
- **Verification:** 158 offline tests passed against an isolated PostgreSQL database. Synthetic live-model evaluations and retrieval benchmarks supplement the deterministic suite.

See [CHANGELOG.md](CHANGELOG.md) for detailed changes and [EVALUATION.md](EVALUATION.md) for reproducible benchmark notes.

<p align="center">
  <img src="docs/assets/donna-day.png" alt="Illustrative view of Donna organizing the day" width="90%">
</p>

## Architecture

<p align="center">
  <img src="docs/assets/architecture.svg" alt="Donna end-to-end architecture" width="100%">
</p>

The model interprets natural-language requests and selects tools. It cannot directly commit a database mutation. The runtime validates structured proposals, the Telegram controller presents the actual proposed changes, and a separate transactional writer processes the user's explicit approval.

| Layer | Responsibilities |
|---|---|
| Telegram adapter | Private-chat allowlist, incoming text, optional transcription, message/card operations |
| Conversation controller | Deduplication, bounded message batching, serialized turns, reply anchors, callback routing |
| Agent runtime | Typed SDK tools, provider abstraction, scoped reads, semantic task inventory and clarification |
| Context and retrieval | Recent turns, old conversation archive, case/entity links, lexical and optional dense retrieval |
| Domain services | Typed case updates, task drafts, agenda views, approval preview, idempotency and version checks |
| PostgreSQL | Authoritative case, reminder, event, message, task, audit and budget state; pg_trgm and pgvector extensions |
| Reminder worker | Lease-based background delivery, retry limits, repeat policy, Done / Snooze / Dismiss |

## How Donna behaves

An illustrative interaction (not a captured production conversation):

> **You:** Tomorrow I need to get groceries, work on my proposal and call Alex at 10.
>
> **Donna:** I have the call at 10 ready for approval. What times should I set for shopping and the proposal?
>
> **You:** Shopping at 9 and the proposal at noon.
>
> **Donna:** Here are two separate reminder proposals, ready to review.

Donna stores each task separately, and an unfinished draft can survive a restart. Asking about tomorrow's agenda reads the stored schedule rather than creating a new task. Canceled reminders do not appear as active appointments.

If a requested reminder is within 30 minutes of another active or tentative reminder, Donna can suggest a nearby alternative. These are point-time reminders, **not calendar events with known durations**. Donna does not yet integrate with an external calendar or assert that a time slot is truly free.

### Human approval

New reminders and case changes are staged for review. The server calculates the proposal's actual contents and presents them in the Telegram card. Destructive operations require a second confirmation. The user can mark an existing reminder Done directly; it stops repeat notifications and updates the task once. A stale, repeated or foreign callback cannot approve an unrelated item.

### Memory and ambiguity

Donna combines a conversation window with a searchable message archive and structured case data. Retrieved text remains evidence rather than an instruction. Original messages are retained when bounded context omits older details. When an item cannot be identified confidently, Donna asks a clarifying question instead of silently writing to a guessed case.

**Retrieval modes:** lexical-only is the lightweight configuration. The OpenAI or Gemini embedding adapters can be enabled independently of the language model for hybrid search. Experimental local ONNX adapters are included in source but are not wired into the default CLI and require separately provisioned models and compatible hardware. The small-server deployment profile uses lexical-only retrieval, so it does not receive the semantic benchmark performance of the optional embedding-enabled profile.

### Privacy and scope

Every case, reminder, task and conversation read/write is scoped to an owner and chat. Keep the bot's user allowlist narrow. The model is not given shell execution, browser access or arbitrary HTTP tools. SDK tracing is disabled by default in the runtime. Users should understand that a configured cloud language model may process the content they send. No credentials, live database, production conversation, or model weights are distributed in this repository.

## Getting started

Requirements: Python 3.11+, PostgreSQL with `vector` (pgvector) and `pg_trgm` extensions, and your own Telegram bot token and language-model API key for live operation.

```sh
git clone https://github.com/smSamani/DonnaAiSecretary.git
cd DonnaAiSecretary
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock
cp .env.example .env
```

Create a fresh, isolated database under a restricted database user with the required extensions, then edit the local `.env` file. The following is an illustrative Gemini-only lexical profile; the key, token and allowed numeric Telegram IDs must be supplied privately.

```dotenv
DATABASE_URL=postgresql://donna@localhost:5432/donna_v2
DONNA_PROVIDER=gemini
DONNA_MODEL=gemini-flash-lite-latest
DONNA_EMBEDDING_PROVIDER=none
DONNA_TIMEZONE=Europe/Istanbul
DONNA_ENABLE_VOICE=false
DONNA_ENABLE_LIVE_API=false
DONNA_ENABLE_TELEGRAM=false
```

```sh
python -m donna init-db
```

To enable optional Gemini voice transcription, install `ffmpeg` on the host and set `DONNA_ENABLE_VOICE=true` and `DONNA_TRANSCRIPTION_BACKEND=gemini`. The adapter uses `DONNA_MODEL` and `GEMINI_API_KEY`, with the existing daily budget reservation. Audio is sent inline to Gemini (maximum two minutes and 8 MB input); there is no persistent file upload. Voice remains off by default. With `DONNA_TRANSCRIPTION_BACKEND=openai`, use an OpenAI API key and the configured transcription model instead.

When you have created the bot, configured its allowlist and key, and set actual provider pricing and a conservative daily budget, set `DONNA_ENABLE_LIVE_API=true` and `DONNA_ENABLE_TELEGRAM=true` in your local configuration and run:

```sh
python -m donna run
```

Do not point v2 at your legacy v1 database; there is no automated data migration. Use a fresh database or develop and test a migration separately. Never migrate or delete production data just to validate a release.

## Tests and evaluation

The offline test command starts its own disposable, socket-only PostgreSQL instance (requires PG17 and pgvector; set `PG_BIN` on non-Homebrew systems). It does not call a cloud model or Telegram.

```sh
bash scripts/test-local.sh
```

Verified for this release: **165 passed**. Tests cover schema, scope, retrieval wiring, stateful multi-task handling, agenda history, conflict warnings, reminder notification lifecycle, Telegram adapter behavior, typed proposals and SDK integration with deterministic scripted models.

The embedding-enabled benchmark used 1,000 fictional cases, 1,000 historical events and 1,000 historical reminders (3,000 vectors). Among 36 labeled synthetic case/event queries, hybrid retrieval returned 35 correct at rank 1 and 36 within the top 3; all four tested reminder-evidence queries retrieved their intended source first. This development corpus is not an independent holdout or a claim of general accuracy. The lightweight lexical deployment is not represented by these metrics. See [EVALUATION.md](EVALUATION.md) for methodology, before/after measurements and caveats.

Live test scripts and evaluation harnesses are intended for synthetic data only. They require separate opt-in, credentials and a disposable test database. They are not part of the offline suite.

## Current limitations

- Natural-language extraction is model-dependent. Incorrectly inferred dates or times are still possible; review cards before approval.
- The agenda is built from Donna's own reminder records, not a calendar. Duration-based conflict detection and external calendar synchronization are not yet implemented.
- Local embedding/reranking adapters are experimental; small-memory systems should use lexical mode. Broader independent multilingual, long-conversation and temporal-conflict evaluation remains open.
- Not every dialogue path has been verified against the live Telegram API. Gemini voice transcription passed a synthetic English API test; real Telegram voice and broader Persian-language voice quality, plus token accounting against real invoices, need more validation.
- Inbound deduplication is at-most-once; a crash before the response can drop a turn. Telegram delivery is not transactionally atomic with PostgreSQL; a crash following a send can duplicate a reminder.
- No migration from the legacy database, no streaming, and not all user content or UI controls are localized.

## Repository layout

```text
donna/       Runtime, domain logic, PostgreSQL schema and Telegram transport
tests/       Deterministic and real isolated-database integration tests
evals/       Synthetic retrieval corpus, evaluation harnesses and reports
scripts/     Offline test runner and optional live smoke tests
docs/assets/ Release artwork and architecture diagram
```

## License

Copyright © Soroush Mohammadi Samani (smSamani). Distributed under the [PolyForm Noncommercial License](LICENSE). Attribution must remain with every copy, modification and redistribution.
