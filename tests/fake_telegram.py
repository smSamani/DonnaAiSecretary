"""In-memory Telegram transport for offline tests. No network, no credentials.

Models the Bot API semantics the code relies on:
- one message-id space per chat shared by user and bot messages (`user_message_id()` allocates);
- the bot may only edit/delete its own messages; editing identical content is 'not modified';
- an edit that passes no keyboard removes it;
- failures can be injected per operation (`fail('edit', EditUnavailable('x'), times=1)`).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from donna.transport import (DeleteUnavailable, EditUnavailable, Keyboard, NotModified, TransportError)


@dataclass
class Msg:
    chat_id: int
    message_id: int
    text: str
    keyboard: Keyboard | None
    reply_to: int | None
    deleted: bool = False
    edits: int = 0


class FakeTransport:
    def __init__(self, start_id: int = 1000):
        self._next = start_id
        self.messages: dict[tuple[int, int], Msg] = {}
        self.bot_ids: set[tuple[int, int]] = set()
        self.calls: list[tuple] = []          # ('send'|'edit'|'delete'|'answer'|'typing', ...)
        self.answers: list[tuple] = []        # (callback_id, text, alert)
        self.deleted: list[tuple[int, int]] = []
        self._fail: dict[str, list] = {}
        self.on_send = None                   # optional hook(chat_id, text) run inside send_message

    # --- test helpers ---
    def user_message_id(self) -> int:
        self._next += 1
        return self._next

    def fail(self, op: str, exc: Exception, times: int = 1):
        self._fail.setdefault(op, []).extend([exc] * times)

    def sent(self, chat_id: int | None = None, kind: str | None = None) -> list[Msg]:
        out = [m for k, m in self.messages.items() if k in self.bot_ids and (chat_id is None or m.chat_id == chat_id)]
        return sorted(out, key=lambda m: m.message_id)

    def visible(self, chat_id: int) -> list[Msg]:
        return [m for m in self.sent(chat_id) if not m.deleted]

    def get(self, chat_id: int, message_id: int) -> Msg:
        return self.messages[(chat_id, message_id)]

    def count(self, op: str) -> int:
        return sum(1 for c in self.calls if c[0] == op)

    def _maybe_fail(self, op: str):
        q = self._fail.get(op)
        if q:
            raise q.pop(0)

    # --- Transport protocol ---
    async def send_message(self, chat_id, text, *, reply_to=None, keyboard=None):
        self.calls.append(('send', chat_id, text, reply_to))
        self._maybe_fail('send')
        if self.on_send:
            self.on_send(chat_id, text)
        mid = self.user_message_id()
        self.messages[(chat_id, mid)] = Msg(chat_id, mid, text, keyboard, reply_to)
        self.bot_ids.add((chat_id, mid))
        return mid

    async def edit_message(self, chat_id, message_id, text, keyboard=None):
        self.calls.append(('edit', chat_id, message_id, text))
        self._maybe_fail('edit')
        m = self.messages.get((chat_id, message_id))
        if m is None or (chat_id, message_id) not in self.bot_ids or m.deleted:
            raise EditUnavailable('message cannot be edited')
        if m.text == text and m.keyboard == keyboard:
            raise NotModified('same content')
        m.text, m.keyboard = text, keyboard
        m.edits += 1

    async def delete_message(self, chat_id, message_id):
        self.calls.append(('delete', chat_id, message_id))
        self._maybe_fail('delete')
        m = self.messages.get((chat_id, message_id))
        if m is None or (chat_id, message_id) not in self.bot_ids or m.deleted:
            raise DeleteUnavailable('cannot delete')
        m.deleted = True
        self.deleted.append((chat_id, message_id))

    async def answer_callback(self, callback_id, text=None, alert=False):
        self.calls.append(('answer', callback_id))
        self._maybe_fail('answer')
        self.answers.append((callback_id, text, alert))

    async def send_typing(self, chat_id):
        self.calls.append(('typing', chat_id))


def buttons(msg: Msg) -> list:
    return [b for row in (msg.keyboard.rows if msg.keyboard else ()) for b in row]


def press(msg: Msg, contains: str):
    """The Button of `msg` whose label contains the text."""
    found = [b for b in buttons(msg) if contains in b.text]
    assert len(found) == 1, f'expected exactly one button containing {contains!r}, got {[b.text for b in buttons(msg)]}'
    return found[0]
