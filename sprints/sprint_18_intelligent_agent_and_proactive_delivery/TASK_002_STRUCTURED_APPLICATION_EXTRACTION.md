# TASK 002 — Structured Application Extraction (LLM)

## Objective

Turn `app/ai/extraction.py` from an empty dataclass into a real LLM service that reads raw text (a job description, an application note, or a follow-up message) and returns a filled `ApplicationExtraction` (company, role, location, work mode, status, contacts, requirements/strengths/gaps, next action + implied date). Wire it into the save path so structured `Job` fields actually get populated instead of the current `company + note + hardcoded role` hack.

## Depends On

- None strictly, but is consumed by TASK_003 (tools) and TASK_005 (agent). Build it as a standalone, testable service.

## Why This Must Happen

`SaveApplicationNoteTool` already persists rich fields (`status`, `location`, `work_mode`, `next_action`, contacts, strengths, gaps, semantic chunks) but nothing fills them — `_execute_save_note` passes only `company_name` + a `role="Analyst" if "analyst" in note` hack. So "paste a JD, track the application" does not really work. This task provides the missing extraction brain.

## Read First (mandatory)

- `REFERENCES.md` → "Structured output" and "Tool-calling agent" (for `with_structured_output`), and "Gemini embeddings".
- `app/ai/extraction.py` (current dataclass — extend it).
- `app/ai/llm_factory.py` (`get_extraction_llm(config)` — Gemini with key rotation, already used by `DonnaPlanner`).
- `app/ai/donna_planner.py` (pattern for `with_structured_output` + deterministic fallback + safe failure).
- `app/tools/save_application_note.py` (consumer — see which `ApplicationExtraction` fields it reads: `company_name, role_title, status, location, work_mode, next_action, contact_name/role/email/phone, user_strengths, user_gaps`).

## Allowed Files

```text
app/ai/extraction.py            (rewrite: schema + LLM service + deterministic fallback)
app/ai/llm_factory.py           (only if a dedicated extraction model getter is needed)
app/graphs/donna_graph.py       (replace the hardcoded extraction in _execute_save_note)
tests/ai/test_extraction.py     (new)
```

## Forbidden Files / Actions

Do not:
- Make the extraction service write the DB (it is pure: text in → structured data out).
- Break the existing `ApplicationExtraction` field names that `save_application_note.py` reads.
- Print secrets.

## Requirements (step by step)

### 1. Schema — extend `ApplicationExtraction`

Keep it a Pydantic v2 `BaseModel` (or dataclass matching current usage — but Pydantic is required for `with_structured_output`). Fields (superset of what the save tool reads; add the new ones):

```python
class ApplicationExtraction(BaseModel):
    is_job_application: bool = False   # True only if the text is really about a job/company
    company_name: Optional[str] = None
    role_title: Optional[str] = None
    location: Optional[str] = None
    work_mode: Optional[str] = None            # remote/hybrid/onsite
    status: Optional[str] = None               # applied/interviewing/offer/rejected/...
    seniority: Optional[str] = None
    salary_text: Optional[str] = None
    source_url: Optional[str] = None
    contact_name: Optional[str] = None
    contact_role: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    key_requirements: List[str] = Field(default_factory=list)
    user_strengths: Optional[str] = None
    user_gaps: Optional[str] = None
    fit_summary: Optional[str] = None
    next_action: Optional[str] = None          # e.g. "follow up with recruiter"
    next_action_at_local: Optional[str] = None # ISO date/datetime if a follow-up time is implied ("next week")
    event_type: Optional[str] = None           # application_saved | follow_up_email | phone_call | interview | note
    confidence: float = 0.0
    normalized_language: str = "en"
```

Keep `company_name, role_title, status, location, work_mode, next_action, contact_*, user_strengths, user_gaps` exactly named so `save_application_note.py` keeps working. (If it currently reads `params.extraction.status` etc., preserve those.)

### 2. Service — `ApplicationExtractor`

```python
class ApplicationExtractor:
    def __init__(self, llm=None, config=None):
        self.config = config
        self._structured = None
        if llm is not None and hasattr(llm, "with_structured_output"):
            try:
                self._structured = llm.with_structured_output(ApplicationExtraction)
            except Exception:
                logger.warning("Extraction structured LLM setup failed; deterministic fallback enabled.")

    @classmethod
    def from_config(cls, config):
        try:
            from app.ai.llm_factory import get_extraction_llm
            return cls(llm=get_extraction_llm(config), config=config)
        except Exception:
            logger.warning("Extractor LLM unavailable; deterministic fallback enabled.")
            return cls(config=config)

    async def extract(self, text, *, now_local=None, timezone="Europe/London",
                      known_companies=None) -> ApplicationExtraction:
        # 1. If no structured LLM -> deterministic fallback (regex: company after "at/@",
        #    role keywords, "next week"/"farda" date parsing via app/utils/time_parser).
        # 2. Else build a strong context-engineered prompt (see below) and call the LLM.
        # 3. On any exception, log safely and return the deterministic fallback.
        ...
```

Prompt requirements (context engineering — write it explicitly, in the style of `DonnaPlanner._build_prompt`):
- Explain the role: extract structured application data from possibly messy English/Persian/Finglish text.
- Define every field and when to fill it.
- `is_job_application` must be False for casual chat / non-job text (so callers can skip saving).
- If the text implies a future follow-up ("call back next week", "hafteye dige"), set `next_action` and compute `next_action_at_local` (ISO) relative to `now_local`.
- Set `event_type` from the content (a fresh JD → `application_saved`; "I emailed them" → `follow_up_email`; "I called" → `phone_call`; "interview scheduled" → `interview`).
- If `known_companies` is provided (a list of the user's existing company names), prefer matching the company to one of them for consistency.
- Output structured data only; do not chat.

### 3. Wire into the save path

In `app/graphs/donna_graph.py` `_execute_save_note`, replace the hardcoded `ApplicationExtraction(company_name=company, role_title="Analyst" if "analyst" in note else None, confidence=1.0)` with a real call:
- Build/hold an `ApplicationExtractor` on the harness (inject via constructor like `planner`/`conversational_llm`; default `ApplicationExtractor.from_config` when a config is available, else a bare deterministic one).
- Call `extraction = await self.extractor.extract(state["user_text"], now_local=self.now_local, known_companies=<optional>)`.
- If `extraction.company_name` is empty, fall back to the planner-provided `company` arg.
- Pass the full `extraction` into `SaveApplicationNoteInput`.
- Add the harness constructor param + thread it through `create_donna_graph_test_harness` and the `JobHunterAgent` adapter, mirroring how `conversational_llm` was wired in Sprint 17.5.

### 4. Keep the deterministic fallback honest

When the LLM is unavailable, the deterministic extractor should still fill `company_name` (from explicit "at X"/"@X" or the planner's company), `role_title` (keyword), and `next_action_at_local` (via `app/utils/time_parser.parse_time`). It must never throw.

## Acceptance Criteria

- Given a realistic JD paragraph, `extract()` returns `is_job_application=True`, a `company_name`, `role_title`, `location`/`work_mode` when present, `key_requirements` non-empty, and a `fit_summary`.
- Given "I emailed Steel Door to follow up", returns `event_type="follow_up_email"`, `company_name="Steel Door"`.
- Given "call them back next week", `next_action_at_local` is a valid ISO date ~7 days out relative to `now_local`.
- Given casual chat ("salam khoobi"), returns `is_job_application=False` and no company.
- With the LLM disabled (no structured LLM), `extract()` still returns a non-throwing deterministic result.
- After wiring, saving a JD populates real `Job` fields (verify via DB in an e2e test), not the hardcoded role.
- No secrets logged.

## Tests Required

`tests/ai/test_extraction.py` (deterministic tests use the no-LLM path; do not call real Gemini in CI):
- `test_deterministic_extract_job_description_company_and_role`
- `test_deterministic_extract_follow_up_event_type`
- `test_deterministic_extract_next_week_date`
- `test_casual_text_is_not_job_application`
- `test_extractor_never_throws_on_garbage_input`

Optionally add one gated live test (skipped unless an env flag + key present) that hits the real LLM.

Also add/extend an e2e test proving `_execute_save_note` persists structured fields (companies/status/location) end-to-end with the deterministic extractor.

## Rollback

The extractor degrades to deterministic automatically if the LLM fails. No flag needed, but if the wiring misbehaves, revert `_execute_save_note` to pass a minimal extraction. Document in HANDOFF.

## Handoff Update Required

Update STATUS.md and HANDOFF.md; note the exact `ApplicationExtraction` field list so downstream tasks (003/005) rely on stable names.

## Prompt To Use

```text
Read the control files, GOAL.md, REFERENCES.md, and this task. Read the official
structured-output docs and record what you used. Implement ONLY TASK 002:
a real extraction service + deterministic fallback, wired into _execute_save_note.
Keep it pure (no DB writes). Run tests + secret scan. Update STATUS and HANDOFF.
```
