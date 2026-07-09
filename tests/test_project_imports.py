import unittest
import importlib
import os
from pathlib import Path

class TestProjectImports(unittest.TestCase):
    def test_core_packages_importable(self):
        core_packages = [
            "app",
            "app.agent",
            "app.ai",
            "app.db",
            "app.graphs",
            "app.memory",
            "app.presentation",
            "app.tools",
            "app.transport",
            "app.utils",
        ]
        
        for pkg in core_packages:
            try:
                importlib.import_module(pkg)
            except ImportError as e:
                self.fail(f"Failed to import {pkg}: {e}")

    def test_no_v1_legacy_modules(self):
        # Scan for any files containing 'v1' or 'legacy' in their name
        app_dir = Path(__file__).parent.parent / "app"
        v1_files = list(app_dir.rglob("*v1*"))
        legacy_files = list(app_dir.rglob("*legacy*"))
        
        self.assertEqual(len(v1_files), 0, f"Found V1 legacy files: {v1_files}")
        self.assertEqual(len(legacy_files), 0, f"Found V1 legacy files: {legacy_files}")

if __name__ == '__main__':
    unittest.main()
