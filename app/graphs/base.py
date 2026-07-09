from typing import TypedDict, Optional, List, Dict, Any

class BaseGraphState(TypedDict, total=False):
    request_id: str
    user_id: str
    chat_id: str
    message_id: str
    text: str
    input_type: str
    timezone: Optional[str]
    reply_to_message_id: Optional[str]
    reply_summary: Optional[str]
    reply_company: Optional[str]
    
    intent: Optional[str]
    memory_snapshot: Optional[Dict[str, Any]]
    resolved_context: Optional[Dict[str, Any]]
    
    tool_input: Optional[Dict[str, Any]]
    tool_result: Optional[Dict[str, Any]]
    
    card_payload: Optional[Dict[str, Any]]
    buttons: Optional[List[Dict[str, Any]]]
    
    needs_user_input: bool
    interrupt_type: Optional[str]
    interrupt_payload: Optional[Dict[str, Any]]
    resume_value: Optional[Any]
    
    idempotency_key: Optional[str]
    action_history_id: Optional[str]
    timeline_ids: Optional[List[str]]
    
    errors: Optional[List[str]]
    warnings: Optional[List[str]]
