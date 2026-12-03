"""Transport-neutral outbound interface and typed error taxonomy.

Nothing here imports aiogram. The controller, card presenter and reminder notifier only
talk to the `Transport` protocol, so they can be driven by the aiogram adapter in
`donna.telegram` or by an in-memory fake in tests.

Telegram semantics this boundary encodes:
- callback_data is opaque and must be 1-64 bytes (checked when a Button is built);
- a bot may only edit/delete messages it sent itself, and `deleteMessage` has a time
  limit (about 48 hours), so both can fail and callers must tolerate that;
- editing a message never produces a push notification;
- editing text without a keyboard removes the inline keyboard (that is how stale
  buttons are disabled);
- message ids and reply parameters are transport state: the model never sees or sets them.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol

MAX_CALLBACK_BYTES = 64


@dataclass(frozen=True)
class Button:
    text: str
    data: str

    def __post_init__(self):
        if not self.text.strip():
            raise ValueError('button text must not be empty')
        n = len(self.data.encode('utf-8'))
        if not 1 <= n <= MAX_CALLBACK_BYTES:
            raise ValueError(f'callback_data must be 1-{MAX_CALLBACK_BYTES} bytes, got {n}')


@dataclass(frozen=True)
class Keyboard:
    rows: tuple[tuple[Button, ...], ...]


class TransportError(Exception):
    """Any failed Telegram call. Messages must never carry credentials."""


class Forbidden(TransportError):
    """Bot blocked / chat unavailable. Permanent: do not retry."""


class RetryAfter(TransportError):
    def __init__(self, seconds: float):
        super().__init__(f'retry after {seconds}s')
        self.seconds = seconds


class EditUnavailable(TransportError):
    """Message cannot be edited (gone, not ours, too old)."""


class DeleteUnavailable(TransportError):
    """Message cannot be deleted (gone, not ours, outside the deletion window)."""


class NotModified(TransportError):
    """Edit would not change the message. Callers treat this as success."""


class Transport(Protocol):
    async def send_message(self, chat_id: int, text: str, *, reply_to: int | None = None,
                           keyboard: Keyboard | None = None) -> int: ...

    async def edit_message(self, chat_id: int, message_id: int, text: str,
                           keyboard: Keyboard | None = None) -> None: ...

    async def delete_message(self, chat_id: int, message_id: int) -> None: ...

    async def answer_callback(self, callback_id: str, text: str | None = None,
                              alert: bool = False) -> None: ...

    async def send_typing(self, chat_id: int) -> None: ...
