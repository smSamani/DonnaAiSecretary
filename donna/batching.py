"""Bounded per-chat debounce of rapid plain-text messages.

Rules (see README):
- consecutive texts are merged only if they have the SAME explicit reply target (both none or the
  same quoted message) and come from the same user; a different reply thread starts a new group;
- slash commands never merge with anything (they are a barrier that closes the open group first);
- a group is closed after `debounce_s` of quiet, at most `max_wait_s` after its first message,
  or immediately when it reaches `max_items` / `max_chars`;
- messages inside a group are ordered by Telegram message id, and the group remembers the LAST
  message id as its reply anchor.
Approval/choice/reminder button presses never enter the batcher.
Pure asyncio; the clock is injectable.
"""
from __future__ import annotations
import asyncio
import bisect
import time
from dataclasses import dataclass, field
from typing import Callable
from uuid import UUID, uuid4
from .policy import BatchPolicy


@dataclass(frozen=True)
class Item:
    chat_id: int
    user_id: int
    message_id: int
    text: str
    reply_to: int | None = None
    update_id: int | None = None

    @property
    def is_command(self) -> bool:
        return self.text.startswith('/')


@dataclass
class Group:
    items: list[Item]
    opened_at: float
    group_id: UUID = field(default_factory=uuid4)

    @property
    def anchor(self) -> int:
        """Last (highest-id) message of the group: what the answer replies to when it needs an anchor."""
        return self.items[-1].message_id

    @property
    def reply_to(self) -> int | None:
        return self.items[0].reply_to

    @property
    def is_command(self) -> bool:
        return len(self.items) == 1 and self.items[0].is_command

    @property
    def text(self) -> str:
        return '\n'.join(i.text for i in self.items)

    def chars(self) -> int:
        return sum(len(i.text) for i in self.items) + max(0, len(self.items) - 1)


class ChatBatcher:
    def __init__(self, policy: BatchPolicy, emit: Callable[[Group], None], clock: Callable[[], float] = time.monotonic):
        self.policy, self.emit, self.clock = policy, emit, clock
        self.open: Group | None = None
        self._timer: asyncio.Task | None = None

    def _compatible(self, g: Group, item: Item) -> bool:
        first = g.items[0]
        return (not item.is_command and not first.is_command and item.user_id == first.user_id
                and item.reply_to == first.reply_to and len(g.items) < self.policy.max_items
                and g.chars() + 1 + len(item.text) <= self.policy.max_chars)

    def add(self, item: Item) -> None:
        """Synchronous (no awaits) so arrival order is the call order."""
        if self.open is not None and not self._compatible(self.open, item):
            self.close()
        if self.open is None:
            self.open = Group([], self.clock())
        g = self.open
        keys = [i.message_id for i in g.items]
        g.items.insert(bisect.bisect_right(keys, item.message_id), item)
        if (item.is_command or self.policy.debounce_s == 0 or len(g.items) >= self.policy.max_items
                or g.chars() >= self.policy.max_chars):
            self.close()
        else:
            self._arm(g)

    def _arm(self, g: Group) -> None:
        if self._timer is not None:
            self._timer.cancel()
        delay = max(0.0, min(self.policy.debounce_s, g.opened_at + self.policy.max_wait_s - self.clock()))
        self._timer = asyncio.get_running_loop().create_task(self._fire(g, delay))

    async def _fire(self, g: Group, delay: float) -> None:
        await asyncio.sleep(delay)
        if self.open is g:
            self._timer = None  # this task is finishing; do not cancel ourselves in close()
            self.close()

    def close(self) -> None:
        """Close the open group (if any) and hand it to the consumer, in order."""
        if self._timer is not None and self._timer is not asyncio.current_task():
            self._timer.cancel()
        self._timer = None
        g, self.open = self.open, None
        if g is not None:
            self.emit(g)
