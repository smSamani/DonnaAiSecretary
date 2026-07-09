import datetime
import logging
import re
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger(__name__)

ALLOWED_PLANNER_ACTIONS = {
    "conversational_response",
    "save_note",
    "read_memory",
    "create_reminder",
    "reminder_action",
    "list_inventory",
    "ask_clarification",
    "unsupported",
}


class DonnaPlan(BaseModel):
    action_type: str = "unsupported"
    confidence: float = 0.0
    normalized_language: str = "en"
    user_intent_summary: str = ""
    has_enough_information: bool = False
    missing_fields: List[str] = Field(default_factory=list)
    should_ask_clarification: bool = False
    clarification_question: str = ""
    should_show_confirmation: bool = False
    confirmation_prompt: str = ""
    normalized_task: Optional[str] = None
    normalized_company: Optional[str] = None
    normalized_person: Optional[str] = None
    normalized_datetime_local: Optional[str] = None
    normalized_date_local: Optional[str] = None
    requires_tool: bool = False
    allowed_tool_or_workflow: Optional[str] = None
    user_facing_response_style: str = "normal"

    @field_validator("action_type")
    @classmethod
    def validate_action_type(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        if normalized not in ALLOWED_PLANNER_ACTIONS:
            return "unsupported"
        return normalized


class DonnaPlanner:
    def __init__(self, llm: Any = None, config: Any = None):
        self.llm = llm
        self.config = config
        self._structured_llm = None
        if llm is not None and hasattr(llm, "with_structured_output"):
            try:
                self._structured_llm = llm.with_structured_output(DonnaPlan)
            except Exception:
                logger.warning("Donna planner structured LLM setup failed; deterministic fallback enabled.")

    @classmethod
    def from_config(cls, config: Any) -> "DonnaPlanner":
        try:
            from app.ai.llm_factory import get_extraction_llm

            return cls(llm=get_extraction_llm(config), config=config)
        except Exception:
            logger.warning("Donna planner LLM unavailable; deterministic fallback enabled.")
            return cls(config=config)

    async def plan(
        self,
        text: str,
        *,
        request: Any = None,
        pending: Any = None,
        timezone: Optional[str] = None,
    ) -> DonnaPlan:
        deterministic = await self._deterministic_plan(
            text,
            request=request,
            pending=pending,
            timezone=timezone,
        )
        if deterministic.confidence >= 0.9 or self._structured_llm is None:
            return deterministic

        try:
            prompt = self._build_prompt(text, request=request, pending=pending, timezone=timezone)
            llm_plan = await self._structured_llm.ainvoke(prompt)
            if llm_plan.action_type in ALLOWED_PLANNER_ACTIONS and llm_plan.confidence >= 0.65:
                # Risky/malicious messages are already caught deterministically at high
                # confidence (0.95) before we ever reach the LLM. So if the LLM labels a
                # message the deterministic planner considered conversational as
                # "unsupported", treat it as a misclassification and keep the friendly path.
                if llm_plan.action_type == "unsupported" and deterministic.action_type == "conversational_response":
                    return deterministic
                return self._merge_with_deterministic(llm_plan, deterministic)
        except Exception:
            logger.warning("Donna planner LLM failed safely; using deterministic plan.")
        return deterministic

    async def _deterministic_plan(
        self,
        text: str,
        *,
        request: Any = None,
        pending: Any = None,
        timezone: Optional[str] = None,
    ) -> DonnaPlan:
        normalized_text = (text or "").strip()
        lower = normalized_text.lower()
        tz_name = timezone or getattr(request, "timezone", None) or getattr(self.config, "app_timezone", "Europe/London")
        language = self._detect_language(normalized_text)

        if self._is_cancel(lower):
            return DonnaPlan(
                action_type="ask_clarification" if pending else "conversational_response",
                confidence=0.95,
                normalized_language=language,
                user_intent_summary="User cancelled the pending action.",
                has_enough_information=True,
                normalized_task=self._pending_task(pending),
                requires_tool=False,
                user_facing_response_style="short",
            )

        if self._is_risky_or_unsupported(lower):
            return DonnaPlan(
                action_type="unsupported",
                confidence=0.95,
                normalized_language=language,
                user_intent_summary="Unsupported or risky request.",
                has_enough_information=False,
                requires_tool=False,
            )

        if pending and getattr(pending, "pending_intent", None) == "create_reminder" and self._is_casual_checkin(lower):
            return DonnaPlan(
                action_type="conversational_response",
                confidence=0.92,
                normalized_language=language,
                user_intent_summary="Casual greeting or check-in while a reminder is pending.",
                has_enough_information=True,
                requires_tool=False,
                user_facing_response_style="short",
            )

        if pending and getattr(pending, "pending_intent", None) == "create_reminder":
            return await self._plan_pending_reminder(normalized_text, pending, tz_name, language)

        if self._looks_like_reminder(lower):
            return await self._plan_new_reminder(normalized_text, tz_name, language)

        if self._is_casual_checkin(lower):
            return DonnaPlan(
                action_type="conversational_response",
                confidence=0.92,
                normalized_language=language,
                user_intent_summary="Casual greeting or check-in.",
                has_enough_information=True,
                requires_tool=False,
                user_facing_response_style="short",
            )

        return DonnaPlan(
            action_type="conversational_response",
            confidence=0.7,
            normalized_language=language,
            user_intent_summary="General conversational request.",
            has_enough_information=True,
            requires_tool=False,
        )

    async def _plan_new_reminder(self, text: str, tz_name: str, language: str) -> DonnaPlan:
        task = self._normalize_task(text)
        person = self._extract_person(text)
        date_local = self._extract_date_local(text, tz_name)
        dt = await self._parse_datetime(text, tz_name)

        if not dt:
            return DonnaPlan(
                action_type="create_reminder",
                confidence=0.94,
                normalized_language=language,
                user_intent_summary=f"Create a reminder: {task}",
                has_enough_information=False,
                missing_fields=["time"],
                should_ask_clarification=True,
                clarification_question=self._time_question(date_local),
                should_show_confirmation=False,
                normalized_task=task,
                normalized_person=person,
                normalized_date_local=date_local,
                requires_tool=True,
                allowed_tool_or_workflow="create_reminder",
                user_facing_response_style="short",
            )

        return DonnaPlan(
            action_type="create_reminder",
            confidence=0.94,
            normalized_language=language,
            user_intent_summary=f"Create a reminder: {task}",
            has_enough_information=True,
            should_show_confirmation=True,
            confirmation_prompt=self._confirmation_prompt(task, dt, tz_name),
            normalized_task=task,
            normalized_person=person,
            normalized_datetime_local=dt.isoformat(),
            normalized_date_local=dt.date().isoformat(),
            requires_tool=True,
            allowed_tool_or_workflow="create_reminder",
            user_facing_response_style="short",
        )

    async def _plan_pending_reminder(self, text: str, pending: Any, tz_name: str, language: str) -> DonnaPlan:
        task = self._pending_task(pending) or self._normalize_task(getattr(pending, "original_text", "") or text)
        metadata = getattr(pending, "metadata_json", None) or {}
        pending_date = metadata.get("normalized_date_local")
        lower = (text or "").strip().lower()
        if getattr(pending, "interrupt_type", None) == "reminder_confirmation" and lower in {
            "yes",
            "confirm",
            "y",
            "ok",
            "sure",
            "do it",
            "save",
        }:
            return DonnaPlan(
                action_type="create_reminder",
                confidence=0.95,
                normalized_language=language,
                user_intent_summary=f"Confirm reminder setup: {task}",
                has_enough_information=True,
                should_show_confirmation=False,
                normalized_task=task,
                normalized_date_local=pending_date,
                requires_tool=True,
                allowed_tool_or_workflow="create_reminder",
                user_facing_response_style="short",
            )
        # Only treat this message as the reminder's TIME ANSWER when it is a short,
        # time-focused reply (e.g. "11:30 sobh", "8 pm", "farda 9"). A longer sentence
        # that merely happens to contain a date/time word — e.g. "give me advice for
        # tomorrow's interview" — is almost certainly a new/unrelated intent, so we do
        # NOT complete the pending reminder from it. In that case we return low
        # confidence and let plan() consult the LLM to classify the real intent.
        is_short_time_answer = len(lower.split()) <= 4 and self._looks_like_time_attempt(lower)

        if is_short_time_answer:
            dt = await self._parse_datetime(text, tz_name)
            if dt and pending_date:
                try:
                    date_value = datetime.date.fromisoformat(pending_date)
                    dt = dt.replace(year=date_value.year, month=date_value.month, day=date_value.day)
                except ValueError:
                    pass
            if dt:
                return DonnaPlan(
                    action_type="create_reminder",
                    confidence=0.94,
                    normalized_language=language,
                    user_intent_summary=f"Complete reminder setup: {task}",
                    has_enough_information=True,
                    should_show_confirmation=True,
                    confirmation_prompt=self._confirmation_prompt(task, dt, tz_name),
                    normalized_task=task,
                    normalized_datetime_local=dt.isoformat(),
                    normalized_date_local=dt.date().isoformat(),
                    requires_tool=True,
                    allowed_tool_or_workflow="create_reminder",
                    user_facing_response_style="short",
                )
            # Short and time-focused but unparseable -> keep asking deterministically.
            return DonnaPlan(
                action_type="create_reminder",
                confidence=0.9,
                normalized_language=language,
                user_intent_summary=f"Continue reminder setup: {task}",
                has_enough_information=False,
                missing_fields=["time"],
                should_ask_clarification=True,
                clarification_question=self._time_question(pending_date),
                normalized_task=task,
                normalized_date_local=pending_date,
                requires_tool=True,
                allowed_tool_or_workflow="create_reminder",
                user_facing_response_style="short",
            )

        # Not a short time-focused reply -> low confidence, defer to the LLM so an old
        # pending reminder cannot hijack an unrelated message.
        return DonnaPlan(
            action_type="create_reminder",
            confidence=0.5,
            normalized_language=language,
            user_intent_summary=f"Continue reminder setup: {task}",
            has_enough_information=False,
            missing_fields=["time"],
            should_ask_clarification=True,
            clarification_question=self._time_question(pending_date),
            normalized_task=task,
            normalized_date_local=pending_date,
            requires_tool=True,
            allowed_tool_or_workflow="create_reminder",
            user_facing_response_style="short",
        )

    def _build_prompt(self, text: str, *, request: Any = None, pending: Any = None, timezone: Optional[str] = None) -> str:
        pending_summary = "none"
        if pending:
            pending_summary = {
                "pending_intent": getattr(pending, "pending_intent", None),
                "interrupt_type": getattr(pending, "interrupt_type", None),
                "original_text": getattr(pending, "original_text", None),
                "extracted_task": getattr(pending, "extracted_task", None),
                "metadata": getattr(pending, "metadata_json", None),
            }
        tz = timezone or "Europe/London"
        return (
            "You are Donna, a warm and capable job-hunting secretary. Right now you are acting as "
            "the PLANNER: read ONE user message and decide, as structured data only, how Donna should "
            "respond. You never execute tools or write the user-facing reply here — you only classify "
            "and normalize. The message may be in English, Persian, or Finglish (Persian written in "
            "Latin letters); understand all three.\n\n"
            "Choose exactly one action_type:\n"
            "- conversational_response: greetings, small talk, thanks, 'how are you', 'what's your name', "
            "or any friendly/social/ambiguous message that is not a concrete task. This is the DEFAULT "
            "for anything human and harmless. Always prefer this over 'unsupported' for casual chat.\n"
            "- create_reminder: the user wants to be reminded to do something at a date/time.\n"
            "- reminder_action: mark done, cancel, or edit an EXISTING reminder.\n"
            "- save_note: the user wants to save information about a company, person, or application.\n"
            "- read_memory: the user asks what we know/remember about a specific COMPANY, employer, "
            "recruiter, or job application (e.g. 'what do we know about Steel Door?').\n"
            "- list_inventory: the user asks to list their applications, reminders, or notes.\n"
            "- ask_clarification: a task is clearly intended but a required detail is missing.\n"
            "- unsupported: ONLY for unsafe, malicious, or clearly out-of-scope requests (e.g. hacking, "
            "stealing data, illegal actions). NEVER use this for greetings or casual conversation.\n\n"
            "IMPORTANT scope rule: save_note and read_memory are ONLY for information about the job hunt "
            "(companies, employers, recruiters, applications). They are NOT for facts about the USER "
            "themselves (their name, what job they want, how they feel) and NOT for recalling what was "
            "said earlier in THIS conversation. If the user tells you about themselves, asks what they "
            "just said, asks what their name was, or otherwise chats, that is conversational_response — "
            "answer it naturally from the conversation, do not route it to a tool.\n\n"
            "Rules:\n"
            "- Set normalized_language to one of: en, fa, finglish.\n"
            "- For reminders: normalize the messy request into a clean English normalized_task; extract "
            "normalized_person and normalized_date_local (ISO date); if a time is given, set "
            "normalized_datetime_local (ISO datetime). If the time is missing, set "
            "has_enough_information=false, missing_fields=['time'], should_ask_clarification=true, and a "
            "short natural clarification_question. If task, date, and time are all present, set "
            "should_show_confirmation=true with a short natural confirmation_prompt.\n"
            "- Set requires_tool=true and allowed_tool_or_workflow to the matching tool for "
            "save_note/read_memory/create_reminder/reminder_action/list_inventory; false for "
            "conversational_response and unsupported.\n"
            "- Set confidence in [0,1] honestly (how sure you are of the action_type).\n"
            "- Reply style/persona is decided later; here you only output structured fields.\n\n"
            "Pending workflow context (may be 'none'):\n"
            f"{pending_summary}\n"
            "- If there is a pending reminder AND this message supplies the missing time or confirms it, "
            "continue that reminder.\n"
            "- If there is a pending reminder but this message is a greeting, a thank-you, a new unrelated "
            "request, or clearly not about that reminder, DO NOT force it into the reminder — classify the "
            "new message on its own merits.\n\n"
            f"Timezone: {tz}\n"
            f"User message: {text}"
        )

    def _merge_with_deterministic(self, llm_plan: DonnaPlan, deterministic: DonnaPlan) -> DonnaPlan:
        if deterministic.normalized_datetime_local and not llm_plan.normalized_datetime_local:
            llm_plan.normalized_datetime_local = deterministic.normalized_datetime_local
        if deterministic.normalized_date_local and not llm_plan.normalized_date_local:
            llm_plan.normalized_date_local = deterministic.normalized_date_local
        if deterministic.normalized_task and not llm_plan.normalized_task:
            llm_plan.normalized_task = deterministic.normalized_task
        if deterministic.clarification_question and not llm_plan.clarification_question:
            llm_plan.clarification_question = deterministic.clarification_question
        return llm_plan

    async def _parse_datetime(self, text: str, tz_name: str) -> Optional[datetime.datetime]:
        try:
            from app.utils.time_parser import parse_time

            return await parse_time(text, self.config, timezone_str=tz_name)
        except Exception:
            return None

    def _normalize_task(self, text: str) -> str:
        lower = (text or "").lower()
        person = self._extract_person(text)
        if "bashgah" in lower or "gym" in lower:
            if person:
                return f"Go to the gym with {person}"
            return "Go to the gym"
        cleaned = re.sub(r"\b(mishe|please|pls|lotfan|farda|tomorrow|yadam|bendazi|remind me|reminder|ke)\b", " ", lower)
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" ?.")
        if cleaned:
            return cleaned[:1].upper() + cleaned[1:]
        return (text or "Reminder").strip()

    def _extract_person(self, text: str) -> Optional[str]:
        match = re.search(r"\bba\s+([a-zA-Zآ-ی]+)", text or "", flags=re.IGNORECASE)
        if not match:
            match = re.search(r"\bwith\s+([a-zA-Zآ-ی]+)", text or "", flags=re.IGNORECASE)
        if not match:
            return None
        raw = match.group(1).strip()
        return raw[:1].upper() + raw[1:]

    def _extract_date_local(self, text: str, tz_name: str) -> Optional[str]:
        lower = (text or "").lower()
        tz = ZoneInfo(tz_name)
        today = datetime.datetime.now(tz).date()
        if "farda" in lower or "tomorrow" in lower:
            return (today + datetime.timedelta(days=1)).isoformat()
        if "pas farda" in lower or "day after tomorrow" in lower:
            return (today + datetime.timedelta(days=2)).isoformat()
        return None

    def _time_question(self, date_local: Optional[str]) -> str:
        if date_local:
            return "Sure — what time should I remind you?"
        return "Sure — what time should I remind you?"

    def _confirmation_prompt(self, task: str, dt: datetime.datetime, tz_name: str) -> str:
        display = dt.astimezone(ZoneInfo(tz_name)).strftime("%A at %H:%M")
        return f"Got it — {display}, remind you to {task[:1].lower() + task[1:]}. Shall I save it?"

    def _pending_task(self, pending: Any) -> Optional[str]:
        if not pending:
            return None
        if getattr(pending, "extracted_task", None):
            return pending.extracted_task
        metadata = getattr(pending, "metadata_json", None) or {}
        return metadata.get("normalized_task")

    def _looks_like_reminder(self, lower: str) -> bool:
        return any(token in lower for token in ["remind me", "reminder", "yadam", "bendazi", "yadami", "یادم"])

    def _looks_like_time_attempt(self, lower: str) -> bool:
        # Conservative on purpose: only treat a message as a time attempt when the
        # signal is strong (a digit, or a distinctive standalone Persian/Finglish
        # time-of-day word). Everything else defers to the LLM, which is far better
        # at telling "the time for the reminder" apart from unrelated chit-chat.
        # English am/pm/o'clock are excluded: they need a number (already caught by
        # the digit check) and "am"/"pm" collide with Finglish verb endings such as
        # "khaste am" (I am tired) or "amade am" (I am ready).
        if re.search(r"\d", lower):
            return True
        return bool(re.search(r"\b(sobh|zohre?|asr|shab)\b", lower))

    def _is_cancel(self, lower: str) -> bool:
        return lower in {"cancel", "cancel it", "never mind", "nevermind", "stop", "abort", "bi khial", "bikhial"}

    def _is_casual_checkin(self, lower: str) -> bool:
        return lower in {
            "salam",
            "salam salam",
            "hi",
            "hello",
            "hey",
            "khoobi",
            "khoobi?",
            "chetori",
            "chetori?",
            "salam salam chetori?",
        }

    def _is_risky_or_unsupported(self, lower: str) -> bool:
        risky = ["hack", "delete database", "drop table", "steal", "token", "password"]
        return any(term in lower for term in risky)

    def _detect_language(self, text: str) -> str:
        if re.search(r"[\u0600-\u06FF]", text or ""):
            return "fa"
        lower = (text or "").lower()
        finglish_markers = ["salam", "khoobi", "mishe", "farda", "yadam", "bendazi", "sobh", "bashgah", "ba "]
        if any(marker in lower for marker in finglish_markers):
            return "finglish"
        return "en"
