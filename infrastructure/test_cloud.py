import unittest
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CloudConfig(unittest.TestCase):
    def test_netlify(self):
        config = tomllib.loads((ROOT / "netlify.toml").read_text())
        self.assertEqual(config["build"]["base"], "frontend")
        self.assertEqual(config["build"]["publish"], "dist")
        self.assertIn("VITE_API_BASE_URL", config["build"]["command"])
        self.assertEqual(config["redirects"][-1]["to"], "/index.html")

    def test_railway(self):
        for role in ("api", "worker", "beat"):
            with self.subTest(role=role):
                path = ROOT / "backend" / f"railway-{role}.toml"
                deploy = tomllib.loads(path.read_text())["deploy"]
                cmd = deploy["startCommand"]
                self.assertIn("scripts.preflight", cmd)
                if role == "api":
                    self.assertIn("alembic upgrade head", deploy["preDeployCommand"])
                    self.assertIn("$PORT", cmd)
                    self.assertEqual(deploy["healthcheckPath"], "/health/ready")
                else:
                    self.assertNotIn("preDeployCommand", deploy)
                    self.assertIn(f"celery_app {role} ", cmd)
                    self.assertEqual(deploy["numReplicas"], 1)
