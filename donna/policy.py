"""Bounded, validated interaction policies. `from_settings` clamps operator values into safe
ranges so a bad .env cannot turn the notifier into a spam loop or the debouncer into a stall."""
from __future__ import annotations
from dataclasses import dataclass


def clamp(value, lo, hi, default):
    try:
        v = type(default)(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


@dataclass(frozen=True)
class BatchPolicy:
    """Per-chat debounce of rapid plain-text messages.
    debounce_s: quiet time after the last message before the group is closed.
    max_wait_s: hard bound from the FIRST message, so a steady trickle cannot postpone forever.
    max_items / max_chars: group size bounds (max_chars stays under the runtime's 8000 limit).
    reply_mode: 'auto' = quote an input only when it disambiguates (see Controller._anchor);
                'always' = always quote the last input of the group."""
    debounce_s: float = 1.2
    max_wait_s: float = 5.0
    max_items: int = 6
    max_chars: int = 7000
    reply_mode: str = 'auto'

    def __post_init__(self):
        if self.debounce_s < 0 or self.max_wait_s < 0 or self.max_items < 1 or self.max_chars < 1:
            raise ValueError('invalid batch policy')
        if self.reply_mode not in ('auto', 'always'):
            raise ValueError('reply_mode must be auto or always')

    @classmethod
    def from_settings(cls, s):
        d = cls()
        return cls(
            debounce_s=clamp(getattr(s, 'donna_debounce_seconds', d.debounce_s), 0.0, 10.0, d.debounce_s),
            max_wait_s=clamp(getattr(s, 'donna_batch_max_wait_seconds', d.max_wait_s), 0.0, 30.0, d.max_wait_s),
            max_items=clamp(getattr(s, 'donna_batch_max_items', d.max_items), 1, 20, d.max_items),
            max_chars=clamp(getattr(s, 'donna_batch_max_chars', d.max_chars), 500, 7500, d.max_chars),
            reply_mode=getattr(s, 'donna_reply_anchor_mode', d.reply_mode) if getattr(s, 'donna_reply_anchor_mode', 'auto') in ('auto', 'always') else d.reply_mode)


@dataclass(frozen=True)
class ReminderPolicy:
    """Escalation policy for one due reminder (see README 'Reminder escalation policy').

    Notification 1 is a NEW alerting message. Repeats happen every `repeat_seconds` while the
    reminder is unacknowledged, at most `max_repeats` of them, so at most 1+max_repeats
    notifications ever. Repeat k (1-based) is a quiet in-place edit when k < escalate_from, and
    an alerting replacement (new message, then retire the previous own card) when
    k >= escalate_from. After the last notification one more interval passes, then the card is
    finalised ('exhausted') with a silent edit and nothing more is sent.
    A failed delivery is retried (same planned action) after `retry_delay_seconds`, honouring
    Telegram's retry_after, at most `max_attempts` consecutive failures, then state 'failed'."""
    repeat_seconds: int = 120
    max_repeats: int = 3
    escalate_from: int = 2
    max_attempts: int = 3
    retry_delay_seconds: int = 30
    snooze_minutes: int = 10
    max_snoozes: int = 5
    lease_seconds: int = 60
    poll_seconds: int = 15

    def __post_init__(self):
        if (self.repeat_seconds < 1 or self.max_repeats < 0 or self.escalate_from < 1 or self.max_attempts < 1
                or self.retry_delay_seconds < 0 or self.snooze_minutes < 1 or self.max_snoozes < 0
                or self.lease_seconds < 1 or self.poll_seconds < 1):
            raise ValueError('invalid reminder policy')

    @property
    def total_notifications(self):
        return 1 + self.max_repeats

    @classmethod
    def from_settings(cls, s):
        d = cls()
        g = lambda name, lo, hi, default: clamp(getattr(s, name, default), lo, hi, default)
        repeat = g('donna_reminder_repeat_seconds', 30, 3600, d.repeat_seconds)
        return cls(
            repeat_seconds=repeat,
            max_repeats=g('donna_reminder_max_repeats', 0, 10, d.max_repeats),
            escalate_from=g('donna_reminder_escalate_from_repeat', 1, 11, d.escalate_from),
            max_attempts=g('donna_reminder_max_attempts', 1, 10, d.max_attempts),
            retry_delay_seconds=min(g('donna_reminder_retry_delay_seconds', 5, 600, d.retry_delay_seconds), repeat),
            snooze_minutes=g('donna_reminder_snooze_minutes', 1, 1440, d.snooze_minutes),
            max_snoozes=g('donna_reminder_max_snoozes', 0, 20, d.max_snoozes),
            lease_seconds=g('donna_reminder_lease_seconds', 10, 600, d.lease_seconds),
            poll_seconds=g('donna_reminder_poll_seconds', 1, 300, d.poll_seconds))
