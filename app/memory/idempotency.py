import hashlib
from typing import Optional

def build_idempotency_key(
    action_type: str,
    user_id: str,
    chat_id: str,
    message_id: Optional[str] = None,
    target_id: Optional[str] = None
) -> str:
    """
    Builds a deterministic idempotency key based on action and context.
    """
    components = [f"action:{action_type}", f"user:{user_id}", f"chat:{chat_id}"]
    
    if message_id:
        components.append(f"msg:{message_id}")
    if target_id:
        components.append(f"target:{target_id}")
        
    raw_key = "|".join(components)
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
