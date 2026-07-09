from typing import Dict, Any

def get_health_status() -> Dict[str, Any]:
    """
    Returns a minimal and safe health status dictionary.
    Does not expose secrets, DB URLs, tokens, or full config.
    """
    return {
        "status": "ok",
        "service": "jobhunting-ai-secretary-v3"
    }
