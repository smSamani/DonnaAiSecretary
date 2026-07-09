import unittest
import tempfile
import os
from pathlib import Path
from scripts.secret_scan import scan_file

class TestSecretScan(unittest.TestCase):
    def test_telegram_token(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("TELEGRAM_BOT_TOKEN=1234567890:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789\n") # secret-allowlist
            filepath = Path(f.name)
            
        issues = scan_file(filepath)
        os.unlink(filepath)
        
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0][1], "Telegram Token")

    def test_allowlist(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("TELEGRAM_BOT_TOKEN=1234567890:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789 # secret-allowlist\n")
            filepath = Path(f.name)
            
        issues = scan_file(filepath)
        os.unlink(filepath)
        
        self.assertEqual(len(issues), 0)

if __name__ == '__main__':
    unittest.main()
