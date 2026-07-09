import pytest
from app.ai.router import RouteResult

def test_route_result_validation():
    # Valid intents
    assert RouteResult(intent="save_note", confidence=0.9).intent == "save_note"
    assert RouteResult(intent="read_memory", confidence=0.9).intent == "read_memory"
    assert RouteResult(intent="create_reminder", confidence=0.9).intent == "create_reminder"
    assert RouteResult(intent="conversational_response", confidence=0.9).intent == "conversational_response"
    
    # Invalid intents fall back to unsupported
    assert RouteResult(intent="some_random_intent", confidence=0.9).intent == "unsupported"
    assert RouteResult(intent="unknown", confidence=0.9).intent == "unsupported"

