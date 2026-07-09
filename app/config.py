import os
from dataclasses import dataclass
from dotenv import load_dotenv

@dataclass
class Config:
    telegram_bot_token: str
    allowed_telegram_user_ids: str
    database_url: str
    app_timezone: str
    llm_provider: str
    llm_model_routing: str
    llm_model_extraction: str
    llm_model_final: str
    embedding_model: str
    langgraph_checkpoint_database_url: str
    log_level: str
    environment: str
    gemini_api_keys: list[str]
    telegram_agent_timeout_seconds: float
    use_donna_graph: bool
    # Sprint 18 — proactive delivery worker (TASK 001)
    reminder_worker_enabled: bool
    reminder_worker_interval_seconds: int
    reminder_worker_batch_size: int
    # Sprint 18 — reserved flags for later tasks (declared now to keep config edits on one owner)
    use_donna_agent: bool
    donna_max_agent_iterations: int
    auto_reminder_suggestions_enabled: bool
    donna_streaming_enabled: bool

def load_config() -> Config:
    load_dotenv()
    required_keys = [
        "TELEGRAM_BOT_TOKEN",
        "ALLOWED_TELEGRAM_USER_IDS",
        "DATABASE_URL",
        "APP_TIMEZONE",
        "LLM_PROVIDER",
        "LLM_MODEL_ROUTING",
        "LLM_MODEL_EXTRACTION",
        "LLM_MODEL_FINAL",
        "EMBEDDING_MODEL",
    ]
    
    missing_keys = [key for key in required_keys if not os.environ.get(key)]
    if missing_keys:
        raise ValueError(f"Missing required configuration values: {', '.join(missing_keys)}")
        
    gemini_keys = []
    for k, v in os.environ.items():
        if k.startswith("GEMINI_API_KEY_") and v.strip():
            gemini_keys.append(v.strip())
            
    # Fallback to single GEMINI_API_KEY if no numbered keys exist
    if not gemini_keys and os.environ.get("GEMINI_API_KEY"):
        gemini_keys.append(os.environ["GEMINI_API_KEY"].strip())
        
    return Config(
        telegram_bot_token=os.environ["TELEGRAM_BOT_TOKEN"],
        allowed_telegram_user_ids=os.environ["ALLOWED_TELEGRAM_USER_IDS"],
        database_url=os.environ["DATABASE_URL"],
        app_timezone=os.environ["APP_TIMEZONE"],
        llm_provider=os.environ["LLM_PROVIDER"],
        llm_model_routing=os.environ["LLM_MODEL_ROUTING"],
        llm_model_extraction=os.environ["LLM_MODEL_EXTRACTION"],
        llm_model_final=os.environ["LLM_MODEL_FINAL"],
        embedding_model=os.environ["EMBEDDING_MODEL"],
        langgraph_checkpoint_database_url=os.environ.get("LANGGRAPH_CHECKPOINT_DATABASE_URL", ""),
        log_level=os.environ.get("LOG_LEVEL", "INFO"),
        environment=os.environ.get("ENVIRONMENT", "development"),
        gemini_api_keys=gemini_keys,
        telegram_agent_timeout_seconds=float(os.environ.get("TELEGRAM_AGENT_TIMEOUT_SECONDS", "30")),
        use_donna_graph=os.environ.get("USE_DONNA_GRAPH", "false").strip().lower() in {"1", "true", "yes", "on"},
        reminder_worker_enabled=os.environ.get("REMINDER_WORKER_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"},
        reminder_worker_interval_seconds=int(os.environ.get("REMINDER_WORKER_INTERVAL_SECONDS", "60")),
        reminder_worker_batch_size=int(os.environ.get("REMINDER_WORKER_BATCH_SIZE", "20")),
        use_donna_agent=os.environ.get("USE_DONNA_AGENT", "false").strip().lower() in {"1", "true", "yes", "on"},
        donna_max_agent_iterations=int(os.environ.get("DONNA_MAX_AGENT_ITERATIONS", "4")),
        auto_reminder_suggestions_enabled=os.environ.get("AUTO_REMINDER_SUGGESTIONS_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"},
        donna_streaming_enabled=os.environ.get("DONNA_STREAMING_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"},
    )
