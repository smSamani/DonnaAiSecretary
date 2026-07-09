# TASK 004 — Smart Case Resolution (find the right application on its own)

## Objective

Build `app/ai/case_resolver.py`: given a user message (and optional extraction), decide which existing `Job` it refers to, so a follow-up like "I heard back from the analyst role" updates the correct case even when the company is not named. Resolution order: explicit company → reply context → active case → alias match → semantic (pgvector) match → LLM disambiguation among candidates → ask the user.

## Depends On

- TASK_002 (extraction gives `company_name`, and can provide `known_companies`).
- TASK_003 (the update tool consumes the resolved `job_id`).

## Why This Must Happen

`ContextResolver` today only handles explicit/reply/active company and cannot find a case from content. `JobAlias` and pgvector `JobChunk` exist but are unused. Feature #2 ("know on its own which company it belongs to, go find the case") is impossible without this.

## Read First (mandatory)

- `REFERENCES.md` → "pgvector" and "Gemini embeddings".
- `app/memory/context_resolver.py` (existing explicit/reply/active logic — wrap, don't discard).
- `app/db/repositories.py` → `JobRepository.find_by_company_name`, `find_by_company_and_role`, `list_open_jobs`; `SemanticChunkRepository.search(embedding, limit)`; `JobAlias` usage.
- `app/db/models.py` → `JobAlias`, `JobChunk(embedding Vector(768))`.

## Allowed Files

```text
app/ai/case_resolver.py             (new)
app/ai/embeddings.py                (new or extend: text -> 768-dim vector via EMBEDDING_MODEL)
app/db/repositories.py              (add JobAliasRepository if missing; add alias lookup + create)
tests/ai/test_case_resolver.py      (new)
```

## Forbidden Files / Actions

Do not:
- Overwrite an explicitly named company with a guessed one (explicit always wins).
- Auto-update a case on a low-confidence guess without asking (below threshold → return `needs_clarification` with candidate names).
- Print secrets.

## Requirements (step by step)

### 1. Embeddings helper (`app/ai/embeddings.py`)

- `async def embed_text(text, config) -> list[float]` using `GoogleGenerativeAIEmbeddings` (model from `config.embedding_model`), returning a 768-dim vector to match `JobChunk.embedding = Vector(768)`. Confirm the configured model outputs 768 dims; if not, document the mismatch and pick a matching model or adjust the column (migration) — but do NOT silently store wrong-dim vectors.
- Safe fallback: if embeddings unavailable, return `None` and let the resolver skip the semantic step.

### 2. Resolver (`app/ai/case_resolver.py`)

```python
@dataclass
class CaseResolution:
    job_id: Optional[str] = None
    company_name: Optional[str] = None
    source: str = "none"        # explicit|reply|active|alias|semantic|llm|ambiguous
    confidence: float = 0.0
    candidates: list = None     # [{job_id, company_name, score}] when ambiguous
    needs_clarification: bool = False

class CaseResolver:
    def __init__(self, session_factory, config, llm=None): ...
    async def resolve(self, *, message_text, extraction=None,
                      explicit_company=None, reply_company=None,
                      active_job_id=None) -> CaseResolution:
        # 1. explicit_company (or extraction.company_name) -> find_by_company_name; if 1 hit, done (source=explicit, conf 1.0)
        # 2. reply_company -> same
        # 3. active_job_id -> load that job (source=active)
        # 4. alias match: normalize message tokens, look up JobAlias; add short-name aliases when jobs are created
        # 5. semantic: embed message_text, SemanticChunkRepository.search(vec, limit=5) -> map chunks to jobs, aggregate scores
        # 6. if exactly one strong candidate (score >= threshold) -> that job (source=semantic)
        # 7. if 2-3 close candidates -> LLM disambiguation: give the LLM the message + candidate {company, role, recent events} and ask which job_id (or "none"); require confidence
        # 8. else -> needs_clarification=True with candidate names for the agent to ask
```

Thresholds and the LLM step must be conservative: when unsure, ask rather than mis-update. Explicit/reply always beat semantic.

### 3. Alias upkeep

- Add a `JobAliasRepository` (create alias, find job by alias). When a `Job` is created (in `SaveApplicationNoteTool`), also store obvious aliases (lowercased company, company without suffixes like "Ltd/Inc/Limited", and the role title). This makes future "the analyst role" or "steel door" resolve without semantics. (You may implement alias creation here and call it from the save tool, or leave a TODO wired in TASK_005 — but at minimum provide the repository + resolver lookup.)

### 4. Populate active case

- Provide a way to know the "active case": the most recently created/updated Job for this user/chat, or the job referenced by the last reminder/card. Expose a helper the agent (TASK_005) will call to set `active_job_id`. Keep it read-only.

## Acceptance Criteria

- Explicit company in the message → resolves to that job (source=explicit), never overridden.
- Reply to a case card → resolves to that job (source=reply).
- Message naming a stored alias ("the analyst role", "steel door") → resolves via alias.
- Message semantically about a stored case but not naming it → resolves via semantic when one strong match exists.
- Two plausible cases → `needs_clarification=True` with candidate company names, no write.
- Embeddings/LLM unavailable → resolver still returns explicit/reply/active/alias results and degrades gracefully (no throw).

## Tests Required

`tests/ai/test_case_resolver.py` (SQLite temp DB; stub embeddings + LLM to avoid network):
- explicit wins over active.
- reply resolves.
- alias resolves.
- semantic single-match resolves (with a fake embedding search returning one job).
- ambiguous → needs_clarification with candidates.
- no-embeddings path does not throw.

## Rollback

Additive service; only TASK_005 wires it in. Safe to land independently.

## Handoff Update Required

Record the `CaseResolution` shape + thresholds in STATUS/HANDOFF for TASK_005.

## Prompt To Use

```text
Read control files, GOAL.md, REFERENCES.md, this task, and app/memory/context_resolver.py.
Read the pgvector + Gemini embeddings docs and record what you used. Implement ONLY TASK 004:
CaseResolver + embeddings helper + alias repo. Conservative: explicit wins, ambiguous asks.
Stub network in tests. Run tests + secret scan. Update STATUS and HANDOFF.
```
