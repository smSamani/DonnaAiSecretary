def redact_secret(value: str) -> str:
    """
    Redacts a secret string for safe logging.
    Leaves the first 3 and last 3 characters visible if the string is long enough.
    Otherwise, returns '***'.
    """
    if not value:
        return ""
    if len(value) <= 6:
        return "***"
    return f"{value[:3]}***{value[-3:]}"
