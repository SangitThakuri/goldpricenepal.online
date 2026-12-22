"""Integration tests for the live-site health check against a local HTTP server."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, ".github", "scripts", "health_check.py")


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class HealthCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.mkdir(os.path.join(self.tmp.name, "data"))
        self.gold = 248100
        self.silver = 3150
        self.write_site(self.gold, self.silver)
        self.server = HTTPServer(
            ("127.0.0.1", 0), partial(QuietHandler, directory=self.tmp.name)
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.tmp.cleanup()

    def stamp(self, hours_ago=1):
        t = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
        return t.strftime("%Y-%m-%dT%H:%M:%SZ")

    def write_site(self, gold, silver, hours_ago=1):
        prices = {
            "gold24kTola": gold,
            "silverTola": silver,
            "updatedAt": self.stamp(hours_ago),
        }
        with open(os.path.join(self.tmp.name, "data", "prices.json"), "w") as fh:
            json.dump(prices, fh)
        with open(os.path.join(self.tmp.name, "data", "rates.json"), "w") as fh:
            json.dump({"usd": {"npr": 147.95}}, fh)
        with open(os.path.join(self.tmp.name, "index.html"), "w") as fh:
            fh.write(
                f'<div id="price-24k">NPR {gold:,}</div>'
                f'<div id="hero-silver-tola">NPR {silver:,}</div>'
            )

    def run_check(self):
        env = {
            **os.environ,
            "SITE_URL": f"http://127.0.0.1:{self.server.server_port}",
        }
        return subprocess.run(
            [sys.executable, SCRIPT], env=env, capture_output=True, text=True, timeout=30
        )

    def test_healthy_site_passes(self):
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_rendered_price_mismatch_fails(self):
        # Simulate a stale cached HTML page: prices.json has the new rate but
        # the deployed home page still renders the old one.
        with open(os.path.join(self.tmp.name, "index.html"), "w") as fh:
            fh.write(f'<div id="price-24k">NPR {self.gold - 500:,}</div>')
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not render", result.stdout)

    def test_stale_price_fails(self):
        self.write_site(self.gold, self.silver, hours_ago=72)
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("old", result.stdout)

    def test_missing_rates_fails(self):
        with open(os.path.join(self.tmp.name, "data", "rates.json"), "w") as fh:
            json.dump({"usd": {}}, fh)
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("USD/NPR", result.stdout)


if __name__ == "__main__":
    unittest.main()
