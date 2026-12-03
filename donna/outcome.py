"""Result of one agent turn, independent of how it is delivered."""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class Outcome:
    text: str
    proposals: list = field(default_factory=list)
    case_id: str | None = None
    # Persisted clarification question (see TelegramStore.create_question), if the model asked one.
    question: dict | None = None
    task_request: str | None = None
    retired_approvals: list = field(default_factory=list)
    retired_questions: list = field(default_factory=list)
