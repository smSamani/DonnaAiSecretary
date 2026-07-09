import logging
from app.utils.sanitization import sanitize_string, redact_user_id

class SanitizedFormatter(logging.Formatter):
    def format(self, record):
        msg = super().format(record)
        return sanitize_string(msg)

def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = SanitizedFormatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger

def log_request(logger, request_id, user_id, intent, tool_selected, status, error_summary=None, action_id=None):
    msg = f"Req:{request_id} User:{redact_user_id(str(user_id))} Intent:{intent} Tool:{tool_selected} Status:{status}"
    if action_id:
        msg += f" Action:{action_id}"
    if error_summary:
        msg += f" Error:{error_summary}"
    logger.info(msg)
