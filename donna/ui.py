"""Deterministic rendering: callback grammar, keyboards, reminder card, text splitting.
Pure functions of server state. The model contributes text content only; it never produces
any of these structures."""
from __future__ import annotations
import re
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo
from .transport import Button, Keyboard

SAFE_TEXT = 4000          # Telegram's hard limit is 4096 characters
MAX_CARD_TEXT = 3600      # approval payloads are never truncated: longer cards are refused

_UUID = r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
_APPROVAL = re.compile(rf'^([adr]):({_UUID})$')      # a: approve, d: confirm destructive, r: reject (legacy grammar)
_CHOICE = re.compile(r'^c:([A-Za-z0-9_-]{6,24})$')   # c:<opaque server token>
_NOTICE = re.compile(rf'^n:([dsx]):({_UUID})$')      # n:<d|s|x>:<reminder id>


@dataclass(frozen=True)
class Callback:
    kind: str   # 'approval' | 'choice' | 'notice'
    verb: str   # approval: a/d/r; choice: 'pick'; notice: d/s/x
    ref: str    # approval id | token | reminder id


def parse_callback(data) -> Callback | None:
    """Strict parse. Anything that does not match the grammar is ignored by the controller."""
    if not isinstance(data, str) or len(data.encode('utf-8')) > 64:
        return None
    if m := _APPROVAL.match(data):
        return Callback('approval', m.group(1), m.group(2))
    if m := _CHOICE.match(data):
        return Callback('choice', 'pick', m.group(1))
    if m := _NOTICE.match(data):
        return Callback('notice', m.group(1), m.group(2))
    return None


def approval_keyboard(pid: str, confirm: bool = False) -> Keyboard:
    first = Button('Confirm deletion/cancellation' if confirm else 'Approve', ('d:' if confirm else 'a:') + pid)
    return Keyboard(((first, Button('Cancel', 'r:' + pid)),))


def choice_keyboard(options: list[dict]) -> Keyboard:
    """One option per row (readable on phones). `options` come from the stored question."""
    return Keyboard(tuple((Button(o['label'], 'c:' + o['token']),) for o in options))


def reminder_keyboard(rid: str, snooze_minutes: int) -> Keyboard:
    return Keyboard(((Button('✅ Done', f'n:d:{rid}'), Button(f'😴 Snooze {snooze_minutes}m', f'n:s:{rid}'),
                      Button('🔕 Dismiss', f'n:x:{rid}')),))


def split_text(text: str, limit: int = SAFE_TEXT, max_parts: int = 4) -> list[str]:
    """Split long model text at paragraph / line / space boundaries. More than `max_parts`
    parts are shortened with an explicit marker instead of flooding the chat."""
    text = (text or '').strip()
    parts: list[str] = []
    while text and len(parts) < max_parts:
        if len(text) <= limit:
            parts.append(text)
            text = ''
            break
        cut = text.rfind('\n\n', 0, limit)
        if cut < limit // 2:
            cut = text.rfind('\n', 0, limit)
        if cut < limit // 2:
            cut = text.rfind(' ', 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    if text:
        note = '…(shortened)'
        parts[-1] = parts[-1][:limit - len(note) - 1].rstrip() + ' ' + note
    return parts


def local_time(value, tz: str) -> str:
    try:
        dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
        return dt.astimezone(ZoneInfo(tz)).strftime('%Y-%m-%d %H:%M %Z')
    except (ValueError, TypeError):
        return str(value)


def reminder_card(view: dict, tz: str, total: int, snooze_minutes: int) -> tuple[str, Keyboard | None]:
    """Reminder card as a pure function of the notice row (joined with reminder and case).
    Whoever mutates the state may re-render it, so the visible card converges to the truth."""
    st = view['state']
    lines = [f"⏰ {view['task']}"]
    if view.get('company'):
        lines.append(f"Case: {view['company']} – {view.get('role') or 'no role'}")
    lines.append(f"Due: {local_time(view['due'], tz)}")
    keyboard = None
    if st in ('notified', 'exhausted'):
        n = max(1, view.get('sent_count') or 1)
        lines.append(f'Reminder {min(n, total)} of {total}')
        if st == 'notified':
            lines.append('Waiting for you: tap Done, Snooze or Dismiss.')
        else:
            lines.append(f'No answer after {total} reminders. It is still pending (see /reminders).')
        keyboard = reminder_keyboard(str(view['reminder_id']), snooze_minutes)
    elif st == 'snoozed':
        lines.append(f"😴 Snoozed until {local_time(view['snoozed_until'], tz)}.")
    elif st == 'acknowledged':
        if view.get('ack_action') == 'done':
            lines.append('✅ Noted as done.')
        else:
            lines.append('🔕 Dismissed. The reminder stays pending but will not repeat.')
    elif view.get('rstatus') == 'completed':
        lines.append('✅ Completed.')
    elif view.get('rstatus') == 'cancelled':
        lines.append('⛔ Cancelled.')
    elif st == 'scheduled':
        lines.append('🔁 Rescheduled. You will be reminded at the new time.')
    else:
        lines.append('Closed.')
    return '\n'.join(lines), keyboard
