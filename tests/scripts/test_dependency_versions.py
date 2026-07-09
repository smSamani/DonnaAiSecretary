import unittest
from scripts.debug_dependency_versions import check_package

class TestDependencyVersions(unittest.TestCase):
    def test_check_package_returns_tuple(self):
        found, version = check_package("nonexistent_package_12345")
        self.assertFalse(found)
        self.assertIsNone(version)

if __name__ == '__main__':
    unittest.main()
