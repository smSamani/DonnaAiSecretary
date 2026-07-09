# Codex Prompt — Sprint 18, TASK 003 + TASK 004 (parallel track)

> Paste everything between the lines below to Codex. It is self-contained and ground-truth
> (verified against the actual repo on 2026-07-09). Another engineer is working TASK 001 + 002
> in parallel and **owns every shared file** — you must not touch those files (see Forbidden).

---

You are implementing **TASK 003** and **TASK 004** of Sprint 18 in the `Ai Secretary`
(JobHuntingAiSecretary V3 / "Donna") Python project. Donna is a Telegram-based AI job-hunting
secretary built on LangChain + LangGraph + SQLAlchemy (async) + PostgreSQL/pgvector, LLM via
Gemini (`langchain-google-genai`).

Work is split for parallel execution. **A second engineer owns the entire shared "spine"
(DB models, migrations, `app/db/repositories.py`, `app/config.py`, `app/main.py`,
`app/tools/save_application_note.py`). You build only new leaf files plus one delete-variant in
`app/tools/reminder_actions.py`.** Every repository method and config value you need is listed
below as a FROZEN INTERFACE — code against these exact signatures. **Do not add them yourself
and do not edit `repositories.py`, `models.py`, `config.py`, `main.py`, or create any Alembic
migration.** If a method below is not yet present in the working tree when you start, still code
your tools/resolver to call it exactly as specified — it will be provided by the other track and
the merge will be clean.

## Mandatory reading before coding (do not code from memory)

1. `docs/ARCHITECTURE_LOCK.md` (v2 — governing design)
2. `docs/PROJECT_SOURCE_OF_TRUTH.md`, `docs/TECH_STACK_LOCK.md`, `docs/MODEL_INDEPENDENCE_PROTOCOL.md`
3. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/GOAL.md`
4. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/DECISIONS.md`
5. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/REFERENCES.md` — **open the official
   pgvector + Gemini-embeddings docs for TASK 004 and record the URLs + exact API facts you used.**
6. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/TASK_003_CASE_UPDATE_CLOSE_DELETE_TOOLS.md`
7. `sprints/sprint_18_intelligent_agent_and_proactive_delivery/TASK_004_SMART_CASE_RESOLUTION.md`
8. `app/tools/save_application_note.py` — **THE structural template. Copy its idempotency +
   action-history + `session.begin()` + safe-failure pattern exactly.**
9. `app/tools/reminder_actions.py` — the pattern for the reminder delete variant.
10. `app/memory/context_resolver.py` — existing explicit/reply/active resolution to wrap (TASK 004).

Then run `git status` / `git diff --stat` and read the real files before editing.

## FROZEN INTERFACE — provided by the other track; import and call, never redefine

These live in `app/db/repositories.py` (added by the spine owner). Signatures are final:

```python
# JobRepository
async def close_job(self, job_id: uuid.UUID, status: str = "closed") -> Optional[Job]: ...
async def delete_job(self, job_id: uuid.UUID) -> bool:
    # Hard-deletes the Job AND its children (Contact, JobEvent, JobChunk, JobAlias),
    # and NULLs job_id on dependent Reminder + ConversationTimeline rows.
    # Returns True if a job row was deleted, False if it did not exist.
    ...
# existing already: create_job, find_by_company_name, find_by_company_and_role, update_job, list_open_jobs

# ReminderRepository
async def delete_reminder(self, reminder_id: uuid.UUID) -> bool:
    # Hard delete. Returns True if a row was deleted, False if it did not exist (safe no-op).
    ...
# existing already: create_reminder, get_reminder, mark_done, cancel_reminder, list_pending, list_for_job

# JobAliasRepository (NEW class provided by spine owner)
class JobAliasRepository(BaseRepository):
    async def create_alias(self, job_id: uuid.UUID, alias: str) -> Optional[JobAlias]:
        # Stores alias lowercased+trimmed; idempotent — returns existing on (job_id, alias) dupe.
        ...
    async def find_jobs_by_alias(self, alias: str) -> Sequence[Job]:
        # Case-insensitive alias match -> the Job rows. Empty if none.
        ...
    async def list_for_job(self, job_id: uuid.UUID) -> Sequence[JobAlias]: ...

# SemanticChunkRepository (already exists; TASK 004 uses it)
async def search(self, embedding: List[float], limit: int = 5) -> Sequence[JobChunk]:
    # NOTE: currently returns [] (pgvector search stub). The spine owner will implement the
    # real cosine query. Code TASK 004 to consume its result (chunks with .job_id) and to
    # degrade gracefully when it returns []. Do not implement the SQL here.
```

Idempotency + action-history helpers (already exist — use verbatim):

```python
from app.memory.idempotency import build_idempotency_key
# build_idempotency_key(action_type, user_id, chat_id, message_id=None, target_id=None) -> str

from app.memory.action_history import ActionHistoryService
from app.db.repositories import ActionHistoryRepository
service = ActionHistoryService(ActionHistoryRepository(session))
# await service.check_duplicate(idem_key) -> DurableActionHistory|None  (dup.status == "succeeded")
# await service.start_action(user_id, chat_id, action_type, idempotency_key, target_type=?, target_id=?, before_snapshot=?)
# await service.mark_success(action_id, after_snapshot=?)
# await service.mark_failure(action_id, error_summary)
```

Safe failure text + sanitizer (use exactly as the template does):
```python
from app.agent.result import SAFE_AGENT_FAILURE_TEXT
from app.utils.sanitization import sanitize_string
```

Config values you may READ (already present; do not add flags): `config.embedding_model`,
`config.llm_provider`, `config.gemini_api_keys`, `config.llm_model_extraction`.
LLM/embeddings construction: mirror `app/ai/llm_factory.py` (`get_gemini_llm_with_rotation`);
for embeddings use `GoogleGenerativeAIEmbeddings(model=config.embedding_model, google_api_key=...)`.

## Allowed files (create/edit ONLY these)

```text
app/tools/update_case.py              (new)
app/tools/close_case.py               (new: CloseCaseTool + DeleteCaseTool)
app/tools/reminder_actions.py         (EDIT: add action_type "delete" only — see below)
app/ai/case_resolver.py               (new)
app/ai/embeddings.py                  (new)
tests/tools/test_update_case.py       (new)
tests/tools/test_close_case.py        (new)
tests/tools/test_reminder_delete.py   (new)
tests/ai/test_case_resolver.py        (new)
```

## Forbidden files / actions (hard stop)

- Do **NOT** edit: `app/db/repositories.py`, `app/db/models.py`, `app/config.py`,
  `app/main.py`, `app/tools/save_application_note.py`, `.env`, `.env.example`, `alembic.ini`,
  anything under `app/db/migrations/`.
- Do **NOT** create any Alembic migration (the spine owner owns the single migration this sprint).
- Do **NOT** delete or mutate real PostgreSQL data. All tests use a temporary SQLite DB.
- Do **NOT** perform a destructive delete without an idempotency key + action-history row.
- Do **NOT** print secrets or `.env` contents.
- Do **NOT** wire these tools into the graph/agent — that is TASK 005. You only build + unit-test them.

---

## TASK 003 — update_case / close_case / delete_case / delete_reminder

### `app/tools/update_case.py` — `UpdateCaseTool`

Copy `SaveApplicationNoteTool` structure (request-scoped `async with self.session_maker() as
session: async with session.begin():`, idempotency, action history, safe failure).

```python
@dataclass
class UpdateCaseInput:
    user_id: str
    chat_id: str
    message_id: str
    job_id: str                      # already-resolved case (TASK 004 provides it)
    event_type: str                  # follow_up_email | phone_call | interview | note | status_change
    summary: str
    content: Optional[str] = None
    job_field_updates: Dict[str, Any] = field(default_factory=dict)

@dataclass
class UpdateCaseOutput:
    success: bool
    job_id: Optional[str] = None
    event_id: Optional[str] = None
    action_history_id: Optional[str] = None
    applied_updates: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
```

Behavior:
- `idem_key = build_idempotency_key("update_case", user_id, chat_id, message_id, target_id=job_id)`.
- Duplicate succeeded → return prior result (success=True).
- Validate `job_id` parses to UUID and the Job exists (`JobRepository.find`… use
  `update_job`/a get; if no getter, `find_by_company_name` is not enough — load via a
  `select`… you MAY read the Job through `job_repo` using existing methods only; if the job is
  missing, return success=False with a warning, no event).
- Create exactly one `JobEvent(job_id, event_type, summary, content)` via `JobEventRepository.create_event`.
- If `job_field_updates` present, **allowlist** keys to exactly:
  `{"status","location","work_mode","next_action","next_action_at","last_contacted_at",
    "contact_name","contact_email","contact_phone","summary"}`.
  Drop unknown keys into `warnings` (do not write them). Apply via `JobRepository.update_job`.
- Optionally create a semantic `JobChunk` from `content` (no embedding needed here; leave
  `embedding` unset — the spine owner backfills embeddings). Use `SemanticChunkRepository.create_chunk`.
- `mark_success(after_snapshot={"job_id":..., "event_id":...})`; on error `mark_failure` +
  `SAFE_AGENT_FAILURE_TEXT` and return safe output.

### `app/tools/close_case.py` — `CloseCaseTool` + `DeleteCaseTool`

```python
@dataclass
class CloseCaseInput:
    user_id: str; chat_id: str; message_id: str
    job_id: str
    status: str = "closed"

@dataclass
class DeleteCaseInput:
    user_id: str; chat_id: str; message_id: str
    job_id: str
```
- `CloseCaseTool`: idempotent (`action_type="close_case"`, target_id=job_id). Calls
  `JobRepository.close_job(job_id, status)`, logs a `JobEvent(event_type="status_change",
  summary=f"Case closed ({status})")`. Duplicate close is safe.
- `DeleteCaseTool`: idempotent (`action_type="delete_case"`, target_id=job_id). **Destructive** —
  before deleting, capture a `before_snapshot` (company_name, role_title, status) for audit, then
  call `JobRepository.delete_job(job_id)`. A second delete → `delete_job` returns False → still
  return success=True with a "already deleted" warning (safe no-op). This tool only ever runs
  after approval (enforced in TASK 005), but still records the action here.

### `app/tools/reminder_actions.py` — add delete variant (EDIT, minimal)

- Extend `ReminderActionInput.action_type` handling to accept `"delete"`.
- In the action branch: `deleted = await reminder_repo.delete_reminder(rem.id)`;
  `output.action_performed = "delete"`; success even if `deleted is False` (safe no-op on missing).
- Keep `mark_done`, `cancel`, `edit_time`, `view_context` exactly as they are. Idempotent via the
  existing pattern (`action_type=f"reminder_delete"`). Do not restructure the file.

---

## TASK 004 — Smart Case Resolution

### `app/ai/embeddings.py`
```python
async def embed_text(text: str, config) -> Optional[list[float]]:
    # GoogleGenerativeAIEmbeddings(model=config.embedding_model, google_api_key=<one of config.gemini_api_keys>)
    # Return a 768-dim vector to match JobChunk.embedding = Vector(768).
    # On any failure / missing key -> return None (resolver then skips the semantic step). Never throw.
```
Verify the configured `EMBEDDING_MODEL` actually emits 768 dims; if it does not, **do not silently
store wrong-dim vectors** — record the mismatch in your handoff note and return None so the pipeline
degrades instead of corrupting data. (Column/model changes are the spine owner's call, not yours.)

### `app/ai/case_resolver.py`
```python
@dataclass
class CaseResolution:
    job_id: Optional[str] = None
    company_name: Optional[str] = None
    source: str = "none"        # explicit|reply|active|alias|semantic|llm|ambiguous
    confidence: float = 0.0
    candidates: list = field(default_factory=list)  # [{job_id, company_name, score}]
    needs_clarification: bool = False

class CaseResolver:
    def __init__(self, session_factory, config, llm=None): ...
    async def resolve(self, *, message_text, extraction=None,
                      explicit_company=None, reply_company=None,
                      active_job_id=None) -> CaseResolution: ...
```
Resolution order (conservative — explicit/reply always beat guesses; when unsure, ask):
1. `explicit_company` (or `extraction.company_name`) → `find_by_company_name`; single hit ⇒
   `source="explicit"`, confidence 1.0.
2. `reply_company` → same ⇒ `source="reply"`.
3. `active_job_id` → load that job ⇒ `source="active"`.
4. Alias: normalize message tokens, `JobAliasRepository.find_jobs_by_alias` ⇒ `source="alias"`.
5. Semantic: `embed_text(message_text)`; if not None, `SemanticChunkRepository.search(vec, 5)`,
   map chunks→jobs, aggregate scores. Exactly one candidate ≥ threshold ⇒ `source="semantic"`.
6. 2–3 close candidates → LLM disambiguation: pass message + each candidate
   `{company, role, recent events}`, ask for the single `job_id` or `"none"`; require the LLM to
   be confident ⇒ `source="llm"`. Otherwise ⇒ step 7.
7. Else `needs_clarification=True` with `candidates` = candidate company names; no write.

Use a module-level constant for the semantic threshold (e.g. `SEMANTIC_MATCH_THRESHOLD = 0.75`),
not a config flag. Everything must degrade gracefully when embeddings/LLM are unavailable (still
return explicit/reply/active/alias results; never throw).

---

## Tests (SQLite temp DB; stub all network — no real Gemini calls)

- `tests/tools/test_update_case.py`: creates one event + applies allowlisted updates + **rejects
  unknown fields** (asserts they are NOT written) + idempotent across duplicate message_id.
- `tests/tools/test_close_case.py`: close sets status + logs status_change event + idempotent;
  delete removes job + children + second delete is a safe no-op success.
- `tests/tools/test_reminder_delete.py`: delete removes the row + idempotent + safe on missing id.
- `tests/ai/test_case_resolver.py`: explicit beats active; reply resolves; alias resolves;
  semantic single-match resolves (inject a fake `search` returning one job's chunk + a fake
  `embed_text`); ambiguous → `needs_clarification` with candidates; no-embeddings path does not throw.

Follow the existing test style/fixtures under `tests/` (SQLite temp DB, async). Do not hit the network.

## Definition of done

- All new tests green; existing suite still green: `pytest -q`.
- `python scripts/secret_scan.py` clean; `python scripts/run_all_debug_checks.py` passes.
- You edited **only** the Allowed files; touched **no** Forbidden file; created **no** migration.
- Append to `sprints/sprint_18_intelligent_agent_and_proactive_delivery/HANDOFF.md` a short block
  with the **exact final input/output dataclass shapes** of `UpdateCaseTool`, `CloseCaseTool`,
  `DeleteCaseTool`, the reminder `delete` variant, and `CaseResolution` — so TASK 005 can bind them.
- Update `STATUS.md`: TASK 003 + 004 → DONE with a one-line summary each.

## Safety (every step)

No secrets in code/logs/commits. Every write idempotent + action-history-audited. Destructive
tools (`delete_case`, reminder `delete`) must only be reachable after approval (TASK 005 wires
that; you just make the tool safe + audited). Never touch real data; SQLite temp DBs only.
