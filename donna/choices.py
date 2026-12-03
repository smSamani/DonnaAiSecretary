"""Typed clarification choices.

The model proposes CONTENT (a question and 2-5 options of a declared kind). It never builds
buttons, tokens or Telegram payloads and cannot execute anything: this module only validates
the proposal and turns it into deterministic, server-labelled options. Tokens, storage and
rendering live in `store.py` and `ui.py`.
"""
from __future__ import annotations
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Literal
from uuid import UUID
from zoneinfo import ZoneInfo
from pydantic import BaseModel, ConfigDict, Field, model_validator

ChoiceKind = Literal['date_time', 'candidate', 'yes_no', 'option']
MIN_OPTIONS, MAX_OPTIONS = 2, 5
LABEL_MAX = 48
FREE_TEXT_LABEL = '✍️ Other…'


def clean(text, limit):
    """Single line, no control characters, bounded length (deterministic)."""
    t = ''.join(' ' if unicodedata.category(ch).startswith('C') else ch for ch in (text or ''))
    t = re.sub(r'\s+', ' ', t).strip()
    return t if len(t) <= limit else t[:limit - 1].rstrip() + '…'


class ChoiceOption(BaseModel):
    """One option. Which fields apply depends on the request kind (see ClarificationRequest)."""
    model_config = ConfigDict(extra='forbid')
    label: str | None = Field(default=None, max_length=120)
    value: str | None = Field(default=None, max_length=200)
    case_id: UUID | None = None


class ClarificationRequest(BaseModel):
    """Model-facing schema for a clarification question.
    kind='yes_no'     -> no options (the server renders Yes / No).
    kind='option'     -> 2-5 options, each with a label (value optional).
    kind='date_time'  -> 2-5 options, each with `value` = timezone-aware ISO-8601 datetime in the future;
                         the server renders the label in the user's timezone.
    kind='candidate'  -> 2-5 options, each with `case_id` of an existing case; the server renders
                         the label from the database (company, role, status)."""
    model_config = ConfigDict(extra='forbid')
    question: str = Field(min_length=3, max_length=400)
    kind: ChoiceKind
    options: list[ChoiceOption] = Field(default_factory=list, max_length=MAX_OPTIONS)
    allow_free_text: bool = True

    @model_validator(mode='after')
    def consistent(self):
        n = len(self.options)
        if self.kind == 'yes_no':
            if n:
                raise ValueError('yes_no questions must not list options')
            return self
        if not MIN_OPTIONS <= n <= MAX_OPTIONS:
            raise ValueError(f'{self.kind} questions need {MIN_OPTIONS}-{MAX_OPTIONS} options')
        for o in self.options:
            if self.kind == 'option':
                if not (o.label and clean(o.label, LABEL_MAX)):
                    raise ValueError('option label required')
                if o.case_id:
                    raise ValueError('case_id is only for candidate questions')
            elif self.kind == 'date_time':
                if not o.value:
                    raise ValueError('date_time options need an ISO value')
                if o.case_id:
                    raise ValueError('case_id is only for candidate questions')
            elif self.kind == 'candidate':
                if not o.case_id:
                    raise ValueError('candidate options need a case_id')
                if o.value:
                    raise ValueError('candidate options take only case_id')
        if self.kind == 'candidate' and len({o.case_id for o in self.options}) != n:
            raise ValueError('duplicate candidate')
        if self.kind == 'option':
            labels = [clean(o.label, LABEL_MAX).casefold() for o in self.options]
            if len(set(labels)) != n:
                raise ValueError('option labels must be distinct')
        return self


@dataclass(frozen=True)
class ResolvedOption:
    """A validated, server-labelled option ready to be stored. kind is 'choice' or 'free_text'."""
    kind: str
    label: str
    value: str | None = None
    case_id: str | None = None


def resolve_options(req: ClarificationRequest, *, tz: str, now: datetime,
                    case_lookup: Callable[[str], dict | None]) -> list[ResolvedOption]:
    """Validate against server state and produce deterministic labels.
    Raises ValueError with a message the model can act on. `case_lookup` must be scoped to the
    requesting owner+chat; an unknown or foreign case id is rejected."""
    if req.kind == 'yes_no':
        return [ResolvedOption('choice', 'Yes', 'yes'), ResolvedOption('choice', 'No', 'no')]
    out: list[ResolvedOption] = []
    if req.kind == 'option':
        for o in req.options:
            label = clean(o.label, LABEL_MAX)
            out.append(ResolvedOption('choice', label, clean(o.value or label, 200)))
    elif req.kind == 'date_time':
        zone = ZoneInfo(tz)
        seen = set()
        for o in req.options:
            try:
                dt = datetime.fromisoformat(o.value)
            except ValueError:
                raise ValueError(f'not an ISO-8601 datetime: {clean(o.value, 40)!r}') from None
            if dt.utcoffset() is None:
                raise ValueError('date_time values need a timezone offset')
            if dt <= now:
                raise ValueError('date_time options must be in the future')
            iso = dt.isoformat()
            if iso in seen:
                raise ValueError('duplicate date_time option')
            seen.add(iso)
            out.append(ResolvedOption('choice', dt.astimezone(zone).strftime('%a %d %b, %H:%M'), iso))
    else:  # candidate
        briefs = []
        for o in req.options:
            b = case_lookup(str(o.case_id))
            if not b:
                raise ValueError('unknown case id; use resolve_case first')
            briefs.append(b)
        labels = [clean(f"{b['company']} – {b['role'] or 'no role'} ({b['status']})", LABEL_MAX) for b in briefs]
        for b, label in zip(briefs, labels):
            if labels.count(label) > 1:  # same company+role+status: tell them apart by creation date
                label = clean(f"{b['company']} – {b['role'] or 'no role'} · {str(b['created_at'])[:10]}", LABEL_MAX)
            out.append(ResolvedOption('choice', label, str(b['id']), str(b['id'])))
        if len({o.label for o in out}) != len(out):
            raise ValueError('candidates cannot be told apart; ask in plain text')
    return out


def selection_turn(prompt: str, kind: str, label: str, value: str | None, case_id: str | None) -> str:
    """The user turn produced by a button press (deterministic, server-written)."""
    lines = ['[Button answer]', f'Question: "{clean(prompt, 400)}"', f'Selected: "{label}"']
    if case_id:
        lines.append(f'Selected case id: {case_id}')
    elif kind == 'date_time' and value:
        lines.append(f'Selected date/time: {value}')
    elif value and value != label:
        lines.append(f'Value: {value}')
    return '\n'.join(lines)
