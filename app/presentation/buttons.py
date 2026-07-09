from typing import List
from dataclasses import dataclass

@dataclass
class ButtonSpec:
    text: str
    callback_data: str
    
    def validate(self) -> bool:
        if not self.text:
            return False
        if not self.callback_data:
            return False
        if len(self.callback_data.encode('utf-8')) > 64:
            return False
        if not self.callback_data.startswith("agent:"):
            return False
        return True

def build_interrupt_keyboard(thread_id: str) -> List[List[ButtonSpec]]:
    return [
        [
            ButtonSpec(text="Confirm", callback_data=f"agent:int:confirm:{thread_id}"),
            ButtonSpec(text="Cancel", callback_data=f"agent:int:cancel:{thread_id}")
        ]
    ]

def build_reminder_keyboard(reminder_id: str) -> List[List[ButtonSpec]]:
    return [
        [
            ButtonSpec(text="Mark Done", callback_data=f"agent:rem:done:{reminder_id}")
        ],
        [
            ButtonSpec(text="Edit Time", callback_data=f"agent:rem:edit_time:{reminder_id}"),
            ButtonSpec(text="Cancel Reminder", callback_data=f"agent:rem:cancel:{reminder_id}")
        ]
    ]

def build_job_context_keyboard(job_id: str) -> List[List[ButtonSpec]]:
    return [
        [
            ButtonSpec(text="View Context", callback_data=f"agent:ctx:job:{job_id}")
        ]
    ]


def build_approval_keyboard(approval_id: str, destructive: bool = False) -> List[List[ButtonSpec]]:
    """
    Generalized approval keyboard for the bounded agent's write actions.

    callback_data grammar: `agent:appr:<action>:<approval_id>` where action is
    approve | reject | confirmdelete. approval_id is the agent thread key (already
    sanitized to [A-Za-z0-9_], so it never contains a ':'). Destructive actions use a
    distinct `confirmdelete` action so an accidental tap is less likely to delete data.
    """
    safe_id = _safe_approval_id(approval_id)
    if destructive:
        return [
            [ButtonSpec(text="Yes, delete", callback_data=f"agent:appr:confirmdelete:{safe_id}")],
            [ButtonSpec(text="Keep it", callback_data=f"agent:appr:reject:{safe_id}")],
        ]
    return [
        [
            ButtonSpec(text="Confirm", callback_data=f"agent:appr:approve:{safe_id}"),
            ButtonSpec(text="Cancel", callback_data=f"agent:appr:reject:{safe_id}"),
        ]
    ]


def _safe_approval_id(approval_id: str) -> str:
    """
    Keep the approval id free of ':' (which would break callback_data parsing) and short
    enough that the whole callback_data stays within Telegram's 64-byte limit. The longest
    prefix is 'agent:appr:confirmdelete:' (25 bytes), leaving ~39 bytes for the id.
    """
    import re

    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", str(approval_id or "")).strip("_") or "wf"
    return cleaned[:38]
