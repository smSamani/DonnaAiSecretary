import json
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from app.ai import embeddings as embeddings_module
from app.db.repositories import (
    JobAliasRepository,
    JobEventRepository,
    JobRepository,
    SemanticChunkRepository,
)


SEMANTIC_MATCH_THRESHOLD = 0.75
LLM_CONFIDENCE_THRESHOLD = 0.75


@dataclass
class CaseResolution:
    job_id: Optional[str] = None
    company_name: Optional[str] = None
    source: str = "none"
    confidence: float = 0.0
    candidates: list = field(default_factory=list)
    needs_clarification: bool = False


class CaseResolver:
    def __init__(self, session_factory, config, llm=None):
        self.session_factory = session_factory
        self.config = config
        self.llm = llm

    async def resolve(
        self,
        *,
        message_text,
        extraction=None,
        explicit_company=None,
        reply_company=None,
        active_job_id=None,
    ) -> CaseResolution:
        try:
            extracted_company = self._extraction_value(extraction, "company_name")
            target_company = explicit_company or extracted_company

            async with self.session_factory() as session:
                job_repo = JobRepository(session)
                alias_repo = JobAliasRepository(session)
                chunk_repo = SemanticChunkRepository(session)
                event_repo = JobEventRepository(session)

                if target_company:
                    resolution = await self._resolve_company(
                        job_repo, target_company, source="explicit", confidence=1.0
                    )
                    if resolution:
                        return resolution
                    return CaseResolution(
                        company_name=target_company,
                        source="explicit",
                        needs_clarification=True,
                    )

                if reply_company:
                    resolution = await self._resolve_company(
                        job_repo, reply_company, source="reply", confidence=1.0
                    )
                    if resolution:
                        return resolution
                    return CaseResolution(
                        company_name=reply_company,
                        source="reply",
                        needs_clarification=True,
                    )

                if active_job_id:
                    active = await self._load_job(job_repo, active_job_id)
                    if active is not None:
                        return CaseResolution(
                            job_id=str(active.id),
                            company_name=active.company_name,
                            source="active",
                            confidence=0.9,
                        )

                alias_candidates = await self._alias_candidates(alias_repo, message_text)
                if len(alias_candidates) == 1:
                    job = alias_candidates[0]
                    return CaseResolution(
                        job_id=str(job.id),
                        company_name=job.company_name,
                        source="alias",
                        confidence=0.9,
                    )
                if len(alias_candidates) > 1:
                    return self._clarify(alias_candidates, source="ambiguous", score=0.65)

                semantic_candidates = await self._semantic_candidates(
                    job_repo, chunk_repo, message_text
                )
                strong = [
                    candidate
                    for candidate in semantic_candidates
                    if candidate["score"] >= SEMANTIC_MATCH_THRESHOLD
                ]
                if len(strong) == 1:
                    return CaseResolution(
                        job_id=strong[0]["job_id"],
                        company_name=strong[0]["company_name"],
                        source="semantic",
                        confidence=strong[0]["score"],
                        candidates=semantic_candidates,
                    )

                if 2 <= len(semantic_candidates) <= 3:
                    llm_resolution = await self._llm_disambiguate(
                        event_repo, message_text, semantic_candidates
                    )
                    if llm_resolution is not None:
                        return llm_resolution

                if semantic_candidates:
                    return CaseResolution(
                        source="ambiguous",
                        confidence=0.0,
                        candidates=semantic_candidates,
                        needs_clarification=True,
                    )

        except Exception:
            return CaseResolution(source="none", needs_clarification=True)

        return CaseResolution(source="none", needs_clarification=True)

    async def _resolve_company(self, job_repo, company_name, *, source, confidence):
        jobs = await job_repo.find_by_company_name(company_name)
        if not jobs:
            open_jobs = await job_repo.list_open_jobs()
            jobs = [
                job
                for job in open_jobs
                if (job.company_name or "").strip().lower()
                == (company_name or "").strip().lower()
            ]
        if len(jobs) == 1:
            job = jobs[0]
            return CaseResolution(
                job_id=str(job.id),
                company_name=job.company_name,
                source=source,
                confidence=confidence,
            )
        if len(jobs) > 1:
            return self._clarify(jobs, source="ambiguous", score=confidence)
        return None

    async def _load_job(self, job_repo, job_id):
        try:
            return await job_repo.get_job(uuid.UUID(str(job_id)))
        except (TypeError, ValueError):
            return None

    async def _alias_candidates(self, alias_repo, message_text):
        seen = {}
        for alias in self._alias_queries(message_text):
            for job in await alias_repo.find_jobs_by_alias(alias):
                seen[str(job.id)] = job
        return list(seen.values())

    def _alias_queries(self, message_text):
        normalized = self._normalize(message_text)
        tokens = normalized.split()
        queries = {normalized}
        for size in range(1, min(4, len(tokens)) + 1):
            for start in range(0, len(tokens) - size + 1):
                phrase = " ".join(tokens[start : start + size])
                if phrase and phrase not in _STOP_ALIASES:
                    queries.add(phrase)
        return sorted(queries, key=lambda value: (-len(value), value))

    async def _semantic_candidates(self, job_repo, chunk_repo, message_text):
        vector = await embeddings_module.embed_text(message_text or "", self.config)
        if vector is None:
            return []

        chunks = await chunk_repo.search(vector, limit=5)
        candidates_by_job = {}
        for index, chunk in enumerate(chunks):
            if not getattr(chunk, "job_id", None):
                continue
            job = await job_repo.get_job(chunk.job_id)
            if job is None:
                continue
            score = self._chunk_score(chunk, index)
            key = str(job.id)
            existing = candidates_by_job.get(key)
            if existing is None or score > existing["score"]:
                candidates_by_job[key] = {
                    "job_id": key,
                    "company_name": job.company_name,
                    "score": score,
                    "role_title": job.role_title,
                }

        return sorted(
            candidates_by_job.values(),
            key=lambda candidate: candidate["score"],
            reverse=True,
        )

    def _chunk_score(self, chunk, index):
        raw_score = getattr(chunk, "score", None)
        if raw_score is not None:
            return float(raw_score)
        distance = getattr(chunk, "distance", None)
        if distance is not None:
            return max(0.0, min(1.0, 1.0 - float(distance)))
        return max(0.0, 0.8 - (index * 0.05))

    async def _llm_disambiguate(self, event_repo, message_text, candidates):
        if self.llm is None:
            return None
        prompt_candidates = []
        for candidate in candidates:
            recent_events = []
            try:
                events = await event_repo.list_for_job(uuid.UUID(candidate["job_id"]))
                recent_events = [
                    {"event_type": event.event_type, "summary": event.summary}
                    for event in events[-3:]
                ]
            except Exception:
                recent_events = []
            prompt_candidates.append(
                {
                    "job_id": candidate["job_id"],
                    "company": candidate["company_name"],
                    "role": candidate.get("role_title"),
                    "recent_events": recent_events,
                }
            )

        prompt = (
            "Choose which job case this user message refers to. "
            "Return compact JSON only with keys job_id and confidence. "
            "Use job_id \"none\" when unsure.\n"
            f"Message: {message_text}\n"
            f"Candidates: {json.dumps(prompt_candidates, default=str)}"
        )
        try:
            response = await self.llm.ainvoke(prompt)
            content = getattr(response, "content", response)
            content = str(content)
            parsed = self._parse_llm_json(content)
            chosen_id = str(parsed.get("job_id", "none"))
            confidence = float(parsed.get("confidence", 0.0))
            if chosen_id == "none" or confidence < LLM_CONFIDENCE_THRESHOLD:
                return None
            for candidate in candidates:
                if candidate["job_id"] == chosen_id:
                    return CaseResolution(
                        job_id=chosen_id,
                        company_name=candidate["company_name"],
                        source="llm",
                        confidence=confidence,
                        candidates=candidates,
                    )
        except Exception:
            return None
        return None

    def _parse_llm_json(self, content):
        try:
            return json.loads(content)
        except Exception:
            match = re.search(r"\{.*\}", content, re.DOTALL)
            if match:
                return json.loads(match.group(0))
        return {}

    def _clarify(self, jobs, *, source, score):
        return CaseResolution(
            source=source,
            confidence=0.0,
            candidates=[
                {
                    "job_id": str(job.id),
                    "company_name": job.company_name,
                    "score": score,
                }
                for job in jobs
            ],
            needs_clarification=True,
        )

    def _extraction_value(self, extraction, key):
        if extraction is None:
            return None
        if isinstance(extraction, dict):
            return extraction.get(key)
        return getattr(extraction, key, None)

    def _normalize(self, text):
        return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (text or "").lower())).strip()


_STOP_ALIASES = {
    "a",
    "an",
    "and",
    "for",
    "from",
    "i",
    "it",
    "my",
    "on",
    "role",
    "the",
    "to",
}
