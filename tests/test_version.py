import unittest
from incbackup import __version__

class TestVersion(unittest.TestCase):
    def test_version_is_string(self):
        self.assertIsInstance(__version__, str)

if __name__ == "__main__":
    unittest.main()
