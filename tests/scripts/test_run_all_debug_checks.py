import unittest
from pathlib import Path

class TestRunAllDebugChecks(unittest.TestCase):
    def test_run_all_script_exists(self):
        root = Path(__file__).parent.parent.parent
        script = root / "scripts" / "run_all_debug_checks.py"
        self.assertTrue(script.exists())
        
    def test_script_contains_expected_commands(self):
        root = Path(__file__).parent.parent.parent
        script = root / "scripts" / "run_all_debug_checks.py"
        content = script.read_text()
        
        expected = [
            "compileall",
            "unittest",
            "secret_scan",
            "debug_dependency_versions"
        ]
        for e in expected:
            self.assertIn(e, content)

if __name__ == '__main__':
    unittest.main()
