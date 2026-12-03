from types import SimpleNamespace
import pytest
from donna.providers import model_for,model_settings_for,GEMINI_BASE_URL
from agents import OpenAIChatCompletionsModel

def test_provider_default_openai():
    assert model_for(SimpleNamespace(donna_provider='openai',donna_model='gpt-6-luna'))=='gpt-6-luna'

def test_gemini_provider_requires_key():
    with pytest.raises(ValueError):
        model_for(SimpleNamespace(donna_provider='gemini',donna_model='gemini-flash-lite-latest',gemini_api_key=''))

def test_gemini_configuration_has_no_responses_specific_parameters():
    settings=model_settings_for(250,'gemini')
    assert settings.max_tokens==250 and settings.store is None and settings.reasoning is None

def test_adapter_constructed_without_network():
    model=model_for(SimpleNamespace(donna_provider='gemini',donna_model='gemini-flash-lite-latest',gemini_api_key='synthetic-not-real'))
    assert isinstance(model,OpenAIChatCompletionsModel)
