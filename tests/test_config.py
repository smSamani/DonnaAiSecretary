import unittest
import os
from unittest.mock import patch
from app.config import load_config
from app.security import redact_secret

class TestConfigAndSecurity(unittest.TestCase):
    def setUp(self):
        # Save original env
        self.original_env = dict(os.environ)
        # Clear env to ensure isolated tests
        os.environ.clear()

    def tearDown(self):
        # Restore original env
        os.environ.clear()
        os.environ.update(self.original_env)

    @patch('app.config.load_dotenv')
    def test_missing_config_raises_error(self, mock_load_dotenv):
        with self.assertRaises(ValueError) as context:
            load_config()
        self.assertIn("Missing required configuration values", str(context.exception))

    @patch('app.config.load_dotenv')
    def test_valid_config_loads_correctly(self, mock_load_dotenv):
        os.environ["TELEGRAM_BOT_TOKEN"] = "token123"
        os.environ["ALLOWED_TELEGRAM_USER_IDS"] = "123,456"
        os.environ["DATABASE_URL"] = "postgres://localhost"
        os.environ["APP_TIMEZONE"] = "Europe/London"
        os.environ["LLM_PROVIDER"] = "openai"
        os.environ["LLM_MODEL_ROUTING"] = "gpt-4"
        os.environ["LLM_MODEL_EXTRACTION"] = "gpt-3.5"
        os.environ["LLM_MODEL_FINAL"] = "gpt-4"
        os.environ["EMBEDDING_MODEL"] = "text-embedding-3"

        config = load_config()
        self.assertEqual(config.telegram_bot_token, "token123")
        self.assertEqual(config.database_url, "postgres://localhost")
        self.assertEqual(config.log_level, "INFO")
        self.assertEqual(config.environment, "development")
        self.assertEqual(config.langgraph_checkpoint_database_url, "")
        
        # Test redaction to ensure no secret values are printed
        redacted_token = redact_secret(config.telegram_bot_token)
        self.assertEqual(redacted_token, "tok***123")

    def test_redact_secret(self):
        self.assertEqual(redact_secret("short"), "***")
        self.assertEqual(redact_secret(""), "")
        self.assertEqual(redact_secret("long_secret_value"), "lon***lue")

if __name__ == '__main__':
    unittest.main()
