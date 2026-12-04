# Changelog

## v2.0.1 — 2026-12-04

- Correct routing of explicit whole-message bulk cancellation requests in English and colloquial Persian. Stage a single confirmation card for pending reminders; preserve historical entries and unscheduled drafts.
- Add optional Gemini voice transcription for Telegram, with bounded FFmpeg conversion, inline audio requests and provider-aware configuration. Voice stays disabled by default.
- Add regression tests for the reported phrases and confirmation, plus mocked Gemini transcription success, empty and error paths.
- 165 offline tests passed against disposable PostgreSQL. A synthetic English audio note succeeded against the live Gemini endpoint on the deployment server; Persian Telegram voice remains pending real-user validation.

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
