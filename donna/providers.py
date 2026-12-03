"""Explicit provider adapters; credentials stay in process memory."""
from __future__ import annotations
from openai import AsyncOpenAI
from agents import OpenAIChatCompletionsModel, ModelSettings
from openai.types.shared import Reasoning

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GEMINI_FLASH_LITE = "gemini-flash-lite-latest"

def model_for(settings):
    if settings.donna_provider == "openai":
        return settings.donna_model
    if settings.donna_provider == "gemini":
        if not settings.gemini_api_key:
            raise ValueError("Gemini API credentials are not configured")
        if not settings.donna_model.startswith("gemini-"):
            raise ValueError("Gemini provider requires a Gemini model ID")
        client = AsyncOpenAI(api_key=settings.gemini_api_key, base_url=GEMINI_BASE_URL,
                             max_retries=0, timeout=30)
        return OpenAIChatCompletionsModel(model=settings.donna_model,openai_client=client)
    raise ValueError("Unknown Donna model provider")

def model_settings_for(max_output, provider="openai"):
    if provider == "gemini":
        # Avoid OpenAI Responses-only settings on the compatibility endpoint.
        return ModelSettings(max_tokens=max_output)
    return ModelSettings(reasoning=Reasoning(effort="low"),max_tokens=max_output,parallel_tool_calls=False,store=False)
