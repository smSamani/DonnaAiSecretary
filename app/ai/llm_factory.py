import logging
from app.config import Config

logger = logging.getLogger(__name__)

def get_gemini_llm_with_rotation(model_name: str, config: Config, temperature: float = 0.0):
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
    except ImportError:
        logger.error("langchain-google-genai not installed.")
        raise ValueError("langchain-google-genai not installed.")

    if not config.gemini_api_keys:
        raise ValueError("No Gemini API keys found in config.")

    llms = []
    for key in config.gemini_api_keys:
        llms.append(ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=key,
            temperature=temperature
        ))
        
    primary = llms[0]
    fallbacks = llms[1:]
    
    if fallbacks:
        return primary.with_fallbacks(fallbacks)
    return primary

def get_routing_llm(config: Config):
    if config.llm_provider.lower() == "gemini":
        return get_gemini_llm_with_rotation(config.llm_model_routing, config)
    else:
        raise NotImplementedError(f"Provider {config.llm_provider} not implemented yet.")

def get_extraction_llm(config: Config):
    if config.llm_provider.lower() == "gemini":
        return get_gemini_llm_with_rotation(config.llm_model_extraction, config)
    else:
        raise NotImplementedError(f"Provider {config.llm_provider} not implemented yet.")

def get_conversational_llm(config: Config):
    if config.llm_provider.lower() == "gemini":
        # Usually conversational models use slightly higher temperature than 0.0 for natural responses
        # But we pass 0.0 inside get_gemini_llm_with_rotation by default. We can use 0.3 for a more natural feel if we want, or default 0.0
        # Let's use 0.2 for conversational model.
        return get_gemini_llm_with_rotation(config.llm_model_final, config, temperature=0.3)
    else:
        raise NotImplementedError(f"Provider {config.llm_provider} not implemented yet.")

