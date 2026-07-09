import re

SECRET_PATTERNS = [
    re.compile(r"\b\d{9,10}:[A-Za-z0-9_-]{35}\b"),
    re.compile(r"\bsk-[a-zA-Z0-9]{32,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"://[^/\s:@]+:[^@\s]+@"),
    re.compile(r"\b(?:postgres|postgresql|mysql|mariadb|mongodb)(?:\+[\w]+)?://[^\s]+", re.IGNORECASE),
    re.compile(
        r"\b(?:TELEGRAM_BOT_TOKEN|GEMINI_API_KEY(?:_\d+)?|DATABASE_URL|LANGGRAPH_CHECKPOINT_DATABASE_URL|PASSWORD|TOKEN|SECRET|API_KEY)\b\s*[:=]\s*[^\s,;]+",
        re.IGNORECASE,
    ),
    re.compile(r"Traceback \(most recent call last\):.*", re.IGNORECASE | re.DOTALL),
]

def sanitize_string(text: str) -> str:
    if not isinstance(text, str):
        return text
    sanitized = text
    for pattern in SECRET_PATTERNS:
        sanitized = pattern.sub("[REDACTED]", sanitized)
    return sanitized

def redact_user_id(user_id: str) -> str:
    if not user_id:
        return "anon"
    if len(user_id) > 4:
        return f"{user_id[:2]}...{user_id[-2:]}"
    return "***"

def telegram_markdown_to_html(text: str) -> str:
    """
    Safely converts Markdown output from an LLM to Telegram-compatible HTML.
    1. Escapes <, >, & safely.
    2. Converts **bold** to <b>bold</b>.
    3. Converts leading * or - to bullet points.
    """
    if not text:
        return ""
        
    import html
    # 1. Escape unsafe HTML tags to prevent ParseMode errors
    safe_text = html.escape(text)
    
    # 2. Convert bold (must not match across newlines greedily)
    safe_text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', safe_text)
    
    # 3. Convert markdown lists to bullet points
    # Matches "* " or "- " at the start of a line
    safe_text = re.sub(r'(?m)^[\*-]\s+(.*)$', r'• \1', safe_text)
    
    return safe_text
