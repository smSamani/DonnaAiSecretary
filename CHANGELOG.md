# Changelog

## v2.1.0-alpha.1 — 2026-12-04

Experimental engineering showcase, kept separate from the v2.0.0 stable release.

- Added optional offline whisper.cpp + FFmpeg speech-to-text for Telegram voice notes, with bounded media decoding and local model configuration.
- Added optional local Tesseract screenshot reading for user-supplied images. Extracted text is displayed as evidence only, not executed.
- Added an extensible typed read-only connector registry and an explicit, owner/chat-scoped MCPVault credential-presence command. No secrets are returned or persisted; mock protocol tested, not connected to a real vault.
- Added adapter tests for authorization, OCR evidence isolation, local transcription routing and bounded downloads.
- Synthetic benchmarks: 4.372-second English voice note transcribed in 2.126 seconds (190 MiB peak child RSS); five expected screenshot fields recovered in 0.189 seconds median (43.4 MiB peak CLI RSS).
- Persian speech recognition, general visual reasoning, live Telegram and a live vault remain unverified. The optional heavy models are disabled by default. The existing production deployment has not changed.

## v2.0.0 — 2026-12-03

A complete rebuild of Donna AI Secretary for model-driven, human-reviewed personal assistance.

### Added
- OpenAI Agents SDK runtime with configurable OpenAI-compatible model providers.
- Durable semantic inventory of independent tasks, missing-field clarification, and multi-turn task drafts.
- Authoritative agenda view for a local date and time period, with confirmed, tentative, unfinished, and historical records separated.
- Nearby-reminder detection and alternative times; requested times stay unchanged unless the user chooses differently.
- Raw conversation archive retrieval with timestamp/speaker filters and nearby evidence.
- Linked case, contact, event, commitment and reminder context.
- Optional hybrid search with OpenAI or Gemini embeddings; lightweight keyword-only deployment profile.
- Experimental local ONNX embeddings/reranker adapters (not enabled in default CLI).
- Typed interactive Telegram options, stable callback identity, reply anchors, per-chat serialized batching, card edits and reminder escalation.
- Synthetic retrieval evaluation corpus and reproducible metrics.

### Changed
- Replaced the legacy LangGraph orchestration and SQLAlchemy layer with a bounded SDK tool interface and parameterized PostgreSQL domain repository.
- All important state changes now go through validated server-generated proposal previews and transactional approval.
- Reminder Done now completes directly and stops notifications; no redundant second approval required.
- Reminder alerts have bounded repeats and a separate notice lifecycle.
- Cost reservations, usage settlement and model configuration are explicit; prices remain operator-provided estimates.
- README redesigned to include system architecture, illustrations, setup and documented limitations.

### Verification
- 158/158 offline tests passed against a new disposable PostgreSQL database; no live credentials or Telegram needed.
- An isolated live Gemini smoke test and synthetic multi-turn/schedule regressions passed during development. These are not guarantees for every natural-language request.
- Optional hybrid retrieval benchmark: 35/36 first-ranked case/event matches, 36/36 top three, and 4/4 reminder source matches on synthetic labeled queries.
- Known limitations: no calendar/duration semantics, no legacy DB migration, incomplete live Telegram/voice qualification, and local ONNX adapters are not integrated in the default runtime.

Previous implementation remains available at the `v1.0.0` Git tag and in repository history.
