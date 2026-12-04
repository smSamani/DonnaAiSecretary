from typing import Literal
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    model_config=SettingsConfigDict(env_file='.env',extra='ignore')
    database_url:str
    openai_api_key:str=''
    gemini_api_key:str=''
    donna_provider:Literal['openai','gemini']='openai'
    donna_embedding_provider:Literal['openai','gemini','none']='openai'
    telegram_bot_token:str=''
    telegram_user_ids:str=''
    donna_model:str='gpt-6-luna'
    donna_timezone:str='Europe/Istanbul'
    donna_max_turns:int=8
    donna_max_output_tokens:int=600
    donna_api_daily_budget_usd:float=0.50
    # Operator-supplied USD per million tokens. Defaults are unverified assumptions: check your provider's price list.
    donna_input_price_per_mtok:float=0.10
    donna_output_price_per_mtok:float=0.50
    donna_embedding_price_per_mtok:float=0.02
    donna_voice_reserve_usd:float=0.02
    donna_active_case_ttl_minutes:int=30
    donna_reminder_worker_enabled:bool=True
    donna_enable_live_api:bool=False
    donna_enable_telegram:bool=False
    donna_transcription_model:str='gpt-4o-mini-transcribe'
    donna_enable_voice:bool=False
    donna_transcription_backend:Literal['openai','whisper_cpp']='openai'
    donna_whisper_model_path:str=''
    donna_whisper_language:str='auto'
    donna_enable_ocr:bool=False
    donna_ocr_languages:str='eng'
    donna_enable_mcpvault:bool=False
    donna_mcpvault_port:int=8765
    donna_mcpvault_token:SecretStr=SecretStr('')
    donna_mcpvault_allowed_sites:str=''
    donna_mcpvault_owner:str=''
    donna_mcpvault_chat:str=''
    # --- Telegram interaction (values are clamped again by donna.policy; see README) ---
    donna_enable_choices:bool=True            # model may ask tap-able clarification questions
    donna_choice_ttl_minutes:int=15           # lifetime of a question's option tokens
    donna_debounce_seconds:float=1.2          # quiet time before a burst of texts is handled
    donna_batch_max_wait_seconds:float=5.0    # hard bound from the first message of a burst
    donna_batch_max_items:int=6
    donna_batch_max_chars:int=7000
    donna_reply_anchor_mode:Literal['auto','always']='auto'
    donna_reminder_repeat_seconds:int=120     # interval between repeat notifications
    donna_reminder_max_repeats:int=3          # repeats after the first notification (total = 1 + this)
    donna_reminder_escalate_from_repeat:int=2 # repeats >= this send a NEW alerting card; earlier ones edit in place
    donna_reminder_max_attempts:int=3         # consecutive failed deliveries before state 'failed'
    donna_reminder_retry_delay_seconds:int=30
    donna_reminder_snooze_minutes:int=10
    donna_reminder_max_snoozes:int=5
    donna_reminder_lease_seconds:int=60
    donna_reminder_poll_seconds:int=15

def parse_allowed_ids(raw:str)->set[int]:
    """TELEGRAM_USER_IDS: comma-separated integers. Raises ValueError on garbage."""
    return {int(x.strip()) for x in (raw or '').split(',') if x.strip()}

def telegram_startup_problems(s)->list[str]:
    """Why the live Telegram bot must not start (empty list = ready). Provider-aware: a key is only
    required when an ENABLED component needs it, so a Gemini-only setup needs no OpenAI key.
    Messages name settings, never values."""
    p=[]
    if not s.donna_enable_live_api:p.append('DONNA_ENABLE_LIVE_API is not enabled')
    if not s.donna_enable_telegram:p.append('DONNA_ENABLE_TELEGRAM is not enabled')
    if not s.telegram_bot_token:p.append('TELEGRAM_BOT_TOKEN is missing')
    try:
        if not parse_allowed_ids(s.telegram_user_ids):p.append('TELEGRAM_USER_IDS allowlist is empty')
    except ValueError:p.append('TELEGRAM_USER_IDS must be comma-separated integers')
    if s.donna_provider=='openai' and not s.openai_api_key:p.append('OPENAI_API_KEY is required for DONNA_PROVIDER=openai')
    if s.donna_provider=='gemini' and not s.gemini_api_key:p.append('GEMINI_API_KEY is required for DONNA_PROVIDER=gemini')
    if s.donna_embedding_provider=='openai' and not s.openai_api_key:p.append('OPENAI_API_KEY is required for DONNA_EMBEDDING_PROVIDER=openai (use gemini or none)')
    if s.donna_embedding_provider=='gemini' and not s.gemini_api_key:p.append('GEMINI_API_KEY is required for DONNA_EMBEDDING_PROVIDER=gemini')
    if s.donna_enable_voice and getattr(s,'donna_transcription_backend','openai')=='openai' and not s.openai_api_key:p.append('OPENAI_API_KEY is required while DONNA_ENABLE_VOICE=true (transcription uses an OpenAI client)')
    if s.donna_enable_voice and getattr(s,'donna_transcription_backend','openai')=='whisper_cpp' and not getattr(s,'donna_whisper_model_path',''):p.append('DONNA_WHISPER_MODEL_PATH is required for local transcription')
    return p
