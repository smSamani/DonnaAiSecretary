"""Structured application extraction.

`ApplicationExtraction` is the structured shape a raw message is turned into before
`SaveApplicationNoteTool` persists it. `ApplicationExtractor` is the service that fills
it: an LLM via `with_structured_output` when available, with a deterministic,
never-throwing fallback otherwise.

Compatibility note (Sprint 18 / TASK 002): this model was previously a dataclass. It is
now a Pydantic v2 BaseModel so it can drive `with_structured_output`. All original field
names AND their list types (`key_requirements`, `user_strengths`, `user_gaps`, `evidence`)
are preserved so existing callers/tests keep working; new fields are additive.
"""
import re
import logging
from datetime import datetime, timedelta
from typing import List, Optional
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class ApplicationExtraction(BaseModel):
    # --- New in Sprint 18 (additive) ---
    is_job_application: bool = False   # False for casual/non-job text so callers can skip saving
    fit_summary: Optional[str] = None
    seniority: Optional[str] = None
    salary_text: Optional[str] = None
    # e.g. application_saved | follow_up_email | phone_call | interview | note | status_change
    event_type: Optional[str] = None
    next_action_at_local: Optional[str] = None   # ISO date/datetime when a follow-up is implied
    normalized_language: str = "en"

    # --- Preserved original fields (names + types unchanged for backward compatibility) ---
    company_name: Optional[str] = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    role_title: Optional[str] = None
    location: Optional[str] = None
    work_mode: Optional[str] = None
    employment_type: Optional[str] = None
    salary_range: Optional[str] = None
    status: Optional[str] = None
    contact_name: Optional[str] = None
    contact_role: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    source_url: Optional[str] = None
    source_platform: Optional[str] = None
    key_requirements: List[str] = Field(default_factory=list)
    user_strengths: List[str] = Field(default_factory=list)
    user_gaps: List[str] = Field(default_factory=list)
    best_experience_to_mention: Optional[str] = None
    best_project_to_mention: Optional[str] = None
    next_action: Optional[str] = None
    suggested_reminder_text: Optional[str] = None
    suggested_reminder_time: Optional[str] = None
    evidence: List[str] = Field(default_factory=list)


_ROLE_KEYWORDS = [
    "software engineer", "data scientist", "data analyst", "machine learning engineer",
    "product manager", "project manager", "backend developer", "frontend developer",
    "full stack developer", "engineer", "developer", "analyst", "scientist", "manager",
    "designer", "consultant", "intern", "architect", "specialist", "director", "recruiter",
]

_JOB_SIGNAL_WORDS = [
    "role", "position", "job", "vacancy", "application", "apply", "applied", "recruiter",
    "interview", "salary", "remote", "hybrid", "onsite", "on-site", "hiring", "offer",
    "cover letter", "resume", "cv", "shغli", "shoghl", "estekhdam", "mosahebe",
]

_FINGLISH_MARKERS = ["salam", "khoobi", "mishe", "farda", "yadam", "bendazi", "sobh", "hafteye", "shoghl"]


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

    async def extract(
        self,
        text: str,
        *,
        now_local: Optional[datetime] = None,
        timezone: str = "Europe/London",
        known_companies: Optional[List[str]] = None,
    ) -> ApplicationExtraction:
        if not text or not text.strip():
            return ApplicationExtraction(is_job_application=False, confidence=0.0)

        if self._structured is None:
            return self._deterministic(text, now_local=now_local, timezone=timezone)

        try:
            prompt = self._build_prompt(
                text, now_local=now_local, timezone=timezone, known_companies=known_companies
            )
            result = await self._structured.ainvoke(prompt)
            if isinstance(result, ApplicationExtraction):
                return result
            if isinstance(result, dict):
                return ApplicationExtraction(**result)
            logger.warning("Extraction LLM returned unexpected type; deterministic fallback.")
        except Exception:
            logger.warning("Extraction LLM failed safely; using deterministic extraction.")
        return self._deterministic(text, now_local=now_local, timezone=timezone)

    # ------------------------------------------------------------------ LLM prompt

    def _build_prompt(self, text, *, now_local, timezone, known_companies):
        now_iso = (now_local or datetime.now(ZoneInfo(timezone))).isoformat()
        companies = ", ".join(known_companies) if known_companies else "none provided"
        return (
            "You are Donna, a meticulous job-hunting secretary. Right now you are the EXTRACTOR: "
            "read ONE message (a job description, an application note, or a follow-up like an email "
            "or phone call) and return STRUCTURED DATA ONLY. The text may be English, Persian, or "
            "Finglish (Persian in Latin letters); understand all three. Do not chat.\n\n"
            "Rules:\n"
            "- is_job_application: TRUE only when the text is really about a job, company, application, "
            "recruiter, or interview. For casual chat / greetings / personal facts, set it FALSE and "
            "leave company_name empty.\n"
            "- company_name, role_title, location, work_mode (remote/hybrid/onsite), status "
            "(applied/interviewing/offer/rejected/...), seniority, salary_text, source_url, contact_* : "
            "fill when present, else leave null.\n"
            "- key_requirements: a short list of the main requirements/skills the role asks for.\n"
            "- user_strengths / user_gaps: lists, only if the message discusses the user's fit.\n"
            "- fit_summary: one sentence on how the user fits, if inferable.\n"
            "- event_type: application_saved for a fresh JD/application; follow_up_email if the user "
            "emailed/followed up; phone_call if they called; interview if an interview is mentioned; "
            "note otherwise.\n"
            "- next_action + next_action_at_local: if a future follow-up is implied ('call back next "
            f"week', 'hafteye dige'), set next_action and compute next_action_at_local as an ISO date "
            f"relative to now = {now_iso} (timezone {timezone}).\n"
            f"- If the company matches one of the user's known companies, prefer that exact name. "
            f"Known companies: {companies}.\n"
            "- normalized_language: en, fa, or finglish.\n"
            "- confidence in [0,1]: how sure you are this is a real job application.\n\n"
            f"Message:\n{text}"
        )

    # ------------------------------------------------------------- deterministic

    def _deterministic(self, text, *, now_local, timezone) -> ApplicationExtraction:
        try:
            lower = text.lower()
            company = self._regex_company(text)
            role = self._regex_role(lower)
            event_type = self._detect_event_type(lower)
            is_job = self._looks_like_job(lower, company, role, event_type)
            next_action_at = self._infer_next_action_date(lower, now_local, timezone)
            next_action = None
            if is_job and ("follow up" in lower or "followup" in lower or event_type == "follow_up_email"):
                next_action = "follow up"
            elif next_action_at:
                next_action = "follow up"
            work_mode = None
            for mode in ("remote", "hybrid", "onsite", "on-site"):
                if mode in lower:
                    work_mode = "onsite" if mode in ("onsite", "on-site") else mode
                    break
            if is_job and event_type is None:
                event_type = "application_saved"
            return ApplicationExtraction(
                is_job_application=is_job,
                company_name=company,
                role_title=role,
                work_mode=work_mode,
                event_type=event_type,
                next_action=next_action,
                next_action_at_local=next_action_at,
                normalized_language=self._detect_language(text),
                confidence=0.5 if is_job else 0.2,
            )
        except Exception:
            # Never throw — worst case, an empty non-job extraction.
            logger.warning("Deterministic extraction failed safely.")
            return ApplicationExtraction(is_job_application=False, confidence=0.0)

    def _regex_company(self, text) -> Optional[str]:
        # 1. "at X" / "@X" (word chars only, so a sentence period ends the company)
        m = re.search(
            r"(?:\bat\s+|@)([A-Z][A-Za-z0-9&\-]*(?:\s+[A-Z][A-Za-z0-9&\-]*){0,3})", text
        )
        if m:
            return self._clean_company(m.group(1))
        # 2. Longest run of 2+ consecutive capitalized words that isn't purely a role phrase.
        runs = re.findall(r"\b([A-Z][a-zA-Z0-9&\-]+(?:\s+[A-Z][a-zA-Z0-9&\-]+)+)\b", text)
        for run in sorted(runs, key=len, reverse=True):
            if run.lower() in _ROLE_KEYWORDS:
                continue
            if all(w.lower() in _ROLE_KEYWORDS for w in run.split()):
                continue
            return self._clean_company(run)
        return None

    def _clean_company(self, raw) -> Optional[str]:
        cleaned = (raw or "").strip().strip(".,;:!?")
        return cleaned or None

    def _regex_role(self, lower) -> Optional[str]:
        for kw in _ROLE_KEYWORDS:  # multi-word keywords are listed first, so they win
            if kw in lower:
                return kw.title()
        return None

    def _detect_event_type(self, lower) -> Optional[str]:
        if "interview" in lower or "mosahebe" in lower:
            return "interview"
        if re.search(r"\b(call|called|phoned|phone)\b", lower):
            return "phone_call"
        if re.search(r"\b(email|emailed|e-mailed)\b", lower) or "follow up" in lower or "followup" in lower:
            return "follow_up_email"
        return None

    def _looks_like_job(self, lower, company, role, event_type) -> bool:
        if company and (role or event_type):
            return True
        if any(word in lower for word in _JOB_SIGNAL_WORDS):
            return True
        return bool(role and event_type)

    def _infer_next_action_date(self, lower, now_local, timezone) -> Optional[str]:
        base = now_local or datetime.now(ZoneInfo(timezone))
        if "next week" in lower or "hafteye dige" in lower or "hafte dige" in lower or "hafteh dige" in lower:
            return (base + timedelta(days=7)).date().isoformat()
        if "next month" in lower:
            return (base + timedelta(days=30)).date().isoformat()
        if "day after tomorrow" in lower or "pas farda" in lower:
            return (base + timedelta(days=2)).date().isoformat()
        if "tomorrow" in lower or "farda" in lower:
            return (base + timedelta(days=1)).date().isoformat()
        return None

    def _detect_language(self, text) -> str:
        if re.search(r"[؀-ۿ]", text or ""):
            return "fa"
        lower = (text or "").lower()
        if any(marker in lower for marker in _FINGLISH_MARKERS):
            return "finglish"
        return "en"
