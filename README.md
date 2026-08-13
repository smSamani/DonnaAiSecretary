<div align="center">

# 🕵️‍♀️ Donna — Personal AI Secretary

**A production-grade, conversational AI agent that tracks your job applications, remembers every case, and proactively reminds you to follow up — all from Telegram, in English, Persian, or Finglish, by text or voice.**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-bounded_agent-1C3C3C)](https://langchain-ai.github.io/langgraph/)
[![Gemini](https://img.shields.io/badge/LLM-Gemini_Flash-4285F4?logo=google&logoColor=white)](https://ai.google.dev/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-336791?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Tests](https://img.shields.io/badge/tests-286_passing-2e7d32)](#-testing--quality)
[![Status](https://img.shields.io/badge/status-live-2e7d32)]()

</div>

---

Donna is not a chatbot with a prompt. She is a **bounded tool-calling agent** built on LangGraph: one LLM that sees the whole conversation, decides which of a set of allow-listed tools to use, **pauses for human approval before every write**, and composes a natural reply — all inside a hard-capped reasoning loop with durable state, idempotent writes, and a full audit trail.

She runs live on a single Telegram poller, backed by PostgreSQL + pgvector, and delivers reminders **proactively** on their due date via a background worker — not just when you ask.

---

## ✨ What she does

| | Capability |
|---|---|
| 📝 | **Tracks applications** — paste a job description or a note; an LLM extracts company, role, location, work-mode, status, contacts, requirements, and fit, and persists a structured case. |
| 🔎 | **Finds the right case on its own** — "I heard back from the analyst role" resolves to the correct company via explicit name → reply context → alias → **pgvector semantic search** → LLM disambiguation. |
| 🔁 | **Logs follow-ups** — emails, calls, interviews, and status changes append to a per-case timeline. |
| ⏰ | **Proactive reminders** — Donna messages you on the due date/time with the task *and* a summary of the linked case. She also **suggests** reminders when a note implies a follow-up. |
| ✋ | **Human-in-the-loop** — every create/update/close/delete is gated behind a scenario-specific approval card with typed buttons; destructive actions get an extra-cautious confirm. |
| 🎙️ | **Voice input** — send a voice note; it's transcribed with Gemini and handled like text. |
| 🌐 | **Trilingual** — understands English, Persian, and Finglish (Persian in Latin script), including casual time expressions ("emshab 10:27 shab", "farda 9 sobh"). |
| 💬 | **Natural conversation** — remembers the thread; chats when you chat, acts only when you want an action. |

---

## 🏗️ Architecture

```mermaid
flowchart TD
    U["📱 Telegram user<br/>(text · voice · button tap)"] --> TG

    subgraph TRANSPORT["Transport — aiogram, single poller"]
        TG["Handlers<br/>text · voice · callbacks"]
        VOICE["🎙️ Voice → Gemini<br/>transcription"]
        TG -.voice.-> VOICE --> TG
    end

    TG --> ADAPTER["JobHunterAgent adapter<br/>(flag-routed, safe fallback)"]

    subgraph AGENT["🧠 Bounded Tool-Calling Agent — LangGraph StateGraph"]
        direction TB
        CTX["context_retrieval<br/>history · active case · now()"] --> LLM
        LLM["agent node<br/>Gemini + bind_tools"] -->|no tool| FINAL
        LLM -->|read tool| EXEC
        LLM -->|write tool| APPROVE["✋ approval_interrupt<br/>(HITL)"]
        APPROVE -->|approve| EXEC["tool_execution<br/>idempotent + audited"]
        APPROVE -->|reject| LLM
        EXEC --> OBS["observation<br/>iteration++ · cap"] --> LLM
        FINAL["final_response<br/>guardrail · persist"]
    end

    ADAPTER --> AGENT

    subgraph TOOLS["🛠️ Allow-listed tools"]
        RD["read_memory · list_inventory<br/>resolve_case · extract_application"]
        WR["save_application · update_case<br/>close/delete_case · create_reminder<br/>reminder_action · clear_reminders"]
    end
    EXEC --> TOOLS

    subgraph INTEL["🔬 Intelligence"]
        EX["LLM extraction"]
        CR["Smart case resolver<br/>alias · pgvector · LLM"]
    end
    TOOLS --> INTEL

    subgraph DATA["🗄️ Persistence — PostgreSQL + pgvector"]
        DB[("Jobs · Events · Contacts<br/>Reminders · Chunks 768-dim<br/>Action history · Timeline")]
        CKPT[("AsyncPostgresSaver<br/>graph checkpoints")]
    end
    TOOLS --> DB
    AGENT --> CKPT

    subgraph WORKER["⏰ Proactive delivery"]
        W["asyncio worker<br/>due reminders · idempotent · sends only"]
    end
    W --> DB
    W --> TG
```

**Design principles enforced in code**

- **The LLM never writes the database.** It only emits tool calls; writes happen exclusively in the tool node, only after approval.
- **Bounded loop.** A hard iteration cap (`DONNA_MAX_AGENT_ITERATIONS`) makes runaway reasoning impossible.
- **Human-in-the-loop by construction.** Every write suspends the graph via a LangGraph `interrupt()` and resumes only on an explicit approve.
- **Everything reversible.** Each capability sits behind an environment flag with a verified one-restart rollback to the previous behavior.

---

## 🧰 Tech stack

| Layer | Technology |
|---|---|
| **Language** | Python 3.11+ (async/await throughout) |
| **Agent runtime** | [LangGraph](https://langchain-ai.github.io/langgraph/) `StateGraph` — nodes, conditional edges, `interrupt()` / `Command(resume=…)`, `AsyncPostgresSaver` checkpointing |
| **LLM orchestration** | LangChain + `langchain-google-genai` |
| **Model** | Google **Gemini Flash** (routing, extraction, conversation, audio transcription) with multi-key rotation & fallbacks |
| **Database** | PostgreSQL + **pgvector** (768-dim embeddings for semantic case resolution) |
| **ORM / migrations** | SQLAlchemy 2.0 (async) + Alembic |
| **Validation** | Pydantic v2 (`with_structured_output`, tool-arg schemas) |
| **Messaging** | aiogram 3.x (Telegram Bot API) — single long-poller; proactive worker only *sends* |
| **Concurrency** | `asyncio` — background reminder worker, live typing indicators |
| **Quality** | pytest (286 passing), deterministic scripted-LLM e2e tests, secret-scan, dependency-pin checks |

---

## 🌟 Engineering highlights

The decisions a reviewer tends to care about:

- **Bounded tool-calling agent, not a prompt chain.** A real LangGraph state machine with typed state, conditional routing, an iteration cap, forced-stop, and a safe fallback to a simpler router if the agent LLM errors.
- **Human-in-the-loop via native interrupts.** Writes suspend the graph and persist to `AsyncPostgresSaver`; a Telegram button tap resumes the exact thread. Callback data is length-bounded and separator-safe so it round-trips through Telegram's 64-byte limit without truncation.
- **Idempotency + audit everywhere.** Every write derives a deterministic idempotency key and records a durable action-history row (pending → succeeded/failed), so duplicate approvals or retries never double-write.
- **Smart case resolution.** Explicit → reply → active → alias → **pgvector cosine search** → LLM disambiguation, with conservative thresholds that *ask* rather than mis-update.
- **Proactive delivery.** An `asyncio` worker wakes on an interval, finds due-and-undelivered reminders, and pushes a summary card — stamping a delivery marker exactly once, retrying safely on failure, never starting a second poller.
- **Multimodal & multilingual.** Voice notes are transcribed by Gemini Flash-Lite; the agent is given the current local time and taught Finglish/Persian time words, so "emshab 10:27 shab" becomes a correctly UTC-stored reminder.
- **Security-first.** Secrets are redacted from every log/response by pattern; a repo secret-scanner gates commits; all config is env-driven with no hardcoded credentials.
- **Operable.** Flag-gated rollout, verified rollback, structured runbooks, and a live smoke process — the system was deployed and validated on production Python 3.11 with the real model and database.

---

## 🔄 A message, end to end

```
User: "I emailed Steel Door to follow up — remind me friday at 2pm to call them"
  │
  ├─ agent sees history + current time, calls resolve_case  → matches the Steel Door case
  ├─ proposes update_case(follow_up_email)                  → approval card  ✋ [Confirm][Cancel]
  ├─ on Confirm → one JobEvent logged (idempotent, audited)
  ├─ proposes create_reminder(task, 2026-…T14:00, job_id)   → approval card  ✋ [Confirm][Cancel]
  └─ on Confirm → reminder stored; the worker delivers it Friday 2pm with a case summary
```

---

## 📁 Project structure

```
app/
├── transport/     Telegram handlers (text, voice, callbacks), delivery, typing indicator
├── graphs/        donna_agent.py (bounded agent), agent_tools.py (tool registry), checkpointing
├── agent/         request/result models, flag-routed adapter with safe fallback
├── ai/            extraction, case_resolver, embeddings, audio transcription, LLM factory
├── tools/         idempotent + audited write/read tools (save, update, close, delete, reminders…)
├── presentation/  scenario approval cards, typed inline-button builders
├── workers/       proactive reminder-delivery worker
├── memory/        idempotency keys, action-history service, context resolver
└── db/            SQLAlchemy models, repositories, Alembic migrations
tests/             unit · integration · e2e (scripted-LLM) · transport · workers
```

---

## 🧪 Testing & quality

- **286 tests passing** — unit, integration, and deterministic end-to-end tests that drive the full agent with a scripted tool-calling LLM (no network), asserting DB state and idempotency rather than brittle wording.
- **Native-interrupt tests** run on Python 3.11 to cover the real approve→resume path against a live checkpointer.
- **Secret scanner** + **dependency-pin checks** run as part of the debug suite.
- Validated live on production Python 3.11 with the real Gemini model and PostgreSQL, including a rollback gate for every feature flag.

---

## ⚙️ Configuration (env-driven)

| Flag | Purpose |
|---|---|
| `USE_DONNA_AGENT` | Enable the bounded tool-calling agent |
| `REMINDER_WORKER_ENABLED` | Proactive reminder delivery |
| `AUTO_REMINDER_SUGGESTIONS_ENABLED` | Suggest case-linked reminders from content |
| `DONNA_MAX_AGENT_ITERATIONS` | Hard cap on the agent loop |
| `DONNA_STREAMING_ENABLED` | Progressive reply streaming |

Model, database, Telegram, and Gemini keys are supplied via environment variables — see `.env.example`.

---

<div align="center">

*Built as an exploration of production-grade agentic architecture: bounded reasoning, human-in-the-loop safety, and durable, auditable state.*

</div>

## 📄 License

The original source code and original project materials in this repository are licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE).

You may use, modify, and redistribute them only for noncommercial purposes. Commercial use, selling the project, charging for access, or using it as part of a paid product or service is not permitted.

**Required attribution:** Copyright © Soroush Mohammadi Samani (smSamani). This attribution must remain with every copy, modified version, and redistribution.

Third-party dependencies, datasets, APIs, trademarks, and other materials remain subject to their own licenses and terms.
