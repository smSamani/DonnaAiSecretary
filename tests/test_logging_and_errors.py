import unittest
from unittest.mock import MagicMock
from app.utils.sanitization import sanitize_string, redact_user_id
from app.logging import get_logger
from app.agent.result import AgentResult
from app.graphs.workflow_runner import WorkflowRunner
import io
import logging

class TestLoggingAndErrors(unittest.IsolatedAsyncioTestCase):
    def test_redact_user_id(self):
        self.assertEqual(redact_user_id("12345678"), "12...78")
        self.assertEqual(redact_user_id("123"), "***")
        self.assertEqual(redact_user_id(None), "anon")

    def test_sanitize_string(self):
        token = "1234567890:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789" # secret-allowlist
        sanitized = sanitize_string(f"Error connecting with token {token}")
        self.assertNotIn(token, sanitized)
        self.assertIn("[REDACTED]", sanitized)

    def test_logger_sanitization(self):
        logger = get_logger("test_logger")
        log_stream = io.StringIO()
        handler = logging.StreamHandler(log_stream)
        from app.logging import SanitizedFormatter
        handler.setFormatter(SanitizedFormatter('%(message)s'))
        logger.addHandler(handler)
        
        token = "1234567890:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789" # secret-allowlist
        logger.info(f"Using {token}")
        
        output = log_stream.getvalue()
        self.assertNotIn(token, output)
        self.assertIn("[REDACTED]", output)
        logger.removeHandler(handler)

    def test_agent_result_hides_traceback(self):
        trace = "Traceback (most recent call last): File 'main.py' line 1 ..."
        res = AgentResult.from_error(trace)
        self.assertEqual(res.response_text, "I could not complete that safely. Please try again or rephrase the request.")
        self.assertNotIn("Traceback", res.response_text)
        
    async def test_workflow_runner_safe_error(self):
        class FailingGraph:
            def invoke(self, state, config):
                raise ValueError("Database connection failed for postgres://admin:pass@host/db") # secret-allowlist
        
        runner = WorkflowRunner(FailingGraph())
        status, thread_id, final_state = await runner.start({})
        self.assertEqual(status, "failed")
        self.assertEqual(final_state["errors"][0], "I could not complete that safely. Please try again or rephrase the request.")

if __name__ == '__main__':
    unittest.main()
