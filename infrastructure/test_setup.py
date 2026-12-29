import tempfile
import unittest
from pathlib import Path

from setup_server import initialize


class TestServerSetup(unittest.TestCase):
    def test_exclusive_configuration(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "backend").mkdir()
            for invalid in ["*", "localhost", "https://host.example.org", "bad.example.org\nX=1"]:
                with self.assertRaises(ValueError):
                    initialize(root, invalid)
            initialize(root, "app.example.org")
            original = (root / ".env").read_bytes()
            with self.assertRaises(FileExistsError):
                initialize(root, "other.example.org")
            self.assertEqual(original, (root / ".env").read_bytes())
            self.assertIn("MSG91_CREDENTIALS_ENCRYPTION_KEY=", (root / "backend/.env").read_text())
