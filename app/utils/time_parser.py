import re
import logging
from datetime import datetime, timedelta, date, time
from typing import Optional, Dict, Any
from zoneinfo import ZoneInfo
from pydantic import BaseModel, Field

from app.config import Config
from app.ai.llm_factory import get_conversational_llm

logger = logging.getLogger(__name__)

class TimeExtraction(BaseModel):
    has_time: bool = Field(description="True if the text contains a valid time/datetime expression.")
    datetime_local: Optional[str] = Field(description="The extracted ISO formatted datetime without timezone, e.g. 2026-07-08T12:00:00")
    confidence: float = Field(description="Confidence between 0.0 and 1.0")
    needs_clarification: bool = Field(description="True if the user's expression is ambiguous and needs clarification.")

def _apply_time_to_date(target_date: date, target_time: time) -> datetime:
    return datetime.combine(target_date, target_time)

def parse_deterministic_time(text: str, now: datetime) -> Optional[datetime]:
    text = text.lower().strip()
    
    # Check if it's already an ISO string (for testing)
    try:
        dt = datetime.fromisoformat(text.replace("z", "+00:00").replace(" ", "T"))
        return dt
    except ValueError:
        pass
        
    # Simple mapping for common hours, preserving HH:MM when present.
    time_match = re.search(r'\b(\d{1,2})(?::(\d{2}))?\b', text)
    hour = int(time_match.group(1)) if time_match else None
    minute = int(time_match.group(2)) if time_match and time_match.group(2) else 0
    
    # Determine base date
    target_date = now.date()
    if "farda" in text or "tomorrow" in text:
        target_date = now.date() + timedelta(days=1)
    elif "pas farda" in text or "day after tomorrow" in text:
        target_date = now.date() + timedelta(days=2)
    
    if hour is not None:
        if "sobh" in text or "morning" in text or "am" in text:
            if hour == 12: hour = 0
        elif "zohr" in text or "baad az zohr" in text or "asr" in text or "shab" in text or "pm" in text:
            if hour < 12: hour += 12
        else:
            # Assume AM for 8-11, PM for 1-7
            if 1 <= hour <= 7:
                hour += 12
        
        try:
            target_time = time(hour=hour, minute=minute)
            return _apply_time_to_date(target_date, target_time)
        except ValueError:
            return None
    
    # If no explicit hour but has relative time
    if "sobh" in text or "morning" in text:
        return _apply_time_to_date(target_date, time(hour=9, minute=0))
    if "zohr" in text or "noon" in text:
        return _apply_time_to_date(target_date, time(hour=12, minute=0))
    if "asr" in text or "afternoon" in text:
        return _apply_time_to_date(target_date, time(hour=16, minute=0))
    if "shab" in text or "night" in text or "evening" in text:
        return _apply_time_to_date(target_date, time(hour=20, minute=0))
    
    return None

async def parse_time_with_llm(text: str, now: datetime, config: Config) -> Optional[datetime]:
    try:
        llm = get_conversational_llm(config)
        structured_llm = llm.with_structured_output(TimeExtraction)
        
        prompt = f"""You are a precise datetime extraction tool. 
Current local time is: {now.isoformat()}
Extract the time intent from the user's message.
The message could be in English, Persian, or Finglish.
User message: "{text}"

Return a structured JSON. If a time is found, format it as ISO local time (YYYY-MM-DDTHH:MM:SS) without timezone.
"""
        result: TimeExtraction = await structured_llm.ainvoke(prompt)
        
        if result.has_time and result.datetime_local and not result.needs_clarification and result.confidence > 0.7:
            return datetime.fromisoformat(result.datetime_local)
        return None
    except Exception as e:
        logger.error(f"LLM time extraction failed: {e}")
        return None

async def parse_time(text: str, config: Config, timezone_str: str = "Europe/London") -> Optional[datetime]:
    tz = ZoneInfo(timezone_str)
    now = datetime.now(tz)
    
    # 1. Deterministic
    dt = parse_deterministic_time(text, now)
    if dt:
        return dt.replace(tzinfo=tz)
        
    # 2. Dateparser (if available, we can add it later if needed, skipping for now per instruction "layered parser")
    try:
        import dateparser
        parsed = dateparser.parse(text, settings={'RELATIVE_BASE': now})
        if parsed:
            return parsed.replace(tzinfo=tz) if parsed.tzinfo is None else parsed
    except ImportError:
        pass
        
    # 3. LLM Fallback
    if config:
        dt = await parse_time_with_llm(text, now, config)
        if dt:
            return dt.replace(tzinfo=tz)
        
    return None
