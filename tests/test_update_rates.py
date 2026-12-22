"""Tests for server-side FX/XAU baking into data/rates.json."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, ".github", "scripts", "update_rates.py")


class UpdateRatesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.mkdir(os.path.join(self.tmp.name, "data"))

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, usd, xau=None, existing=None):
        rates_path = os.path.join(self.tmp.name, "rates_raw.json")
        xau_path = os.path.join(self.tmp.name, "xau_raw.json")
        with open(rates_path, "w") as fh:
            json.dump(usd, fh)
        with open(xau_path, "w") as fh:
            json.dump(xau if xau is not None else {}, fh)
        if existing is not None:
            with open(os.path.join(self.tmp.name, "data", "rates.json"), "w") as fh:
                json.dump(existing, fh)

        env = {
            **os.environ,
            "RATES_RAW_PATH": rates_path,
            "XAU_RAW_PATH": xau_path,
        }
        proc = subprocess.run(
            [sys.executable, SCRIPT], cwd=self.tmp.name, env=env,
            capture_output=True, text=True,
        )
        out = os.path.join(self.tmp.name, "data", "rates.json")
        data = json.load(open(out)) if os.path.exists(out) else None
        return proc, data

    def test_writes_npr_and_xau(self):
        _, data = self.run_script(
            {"date": "2026-12-21", "usd": {"npr": 147.95, "inr": 90.1}},
            {"date": "2026-12-21", "xau": {"usd": 3659.44}},
        )
        self.assertEqual(data["usd"]["npr"], 147.95)
        self.assertEqual(data["xau"]["usd"], 3659.44)
        self.assertEqual(data["date"], "2026-12-21")

    def test_missing_npr_keeps_existing_file(self):
        existing = {"date": "2026-12-20", "usd": {"npr": 147.0}}
        _, data = self.run_script({"date": "2026-12-21", "usd": {}}, existing=existing)
        self.assertEqual(data, existing)

    def test_second_run_is_noop(self):
        payload = ({"date": "2026-12-21", "usd": {"npr": 147.95}},
                   {"date": "2026-12-21", "xau": {"usd": 3659.44}})
        self.run_script(*payload)
        proc, data = self.run_script(*payload)
        self.assertIn("unchanged", proc.stdout)
        self.assertEqual(data["usd"]["npr"], 147.95)

    def test_missing_xau_still_writes_fx(self):
        _, data = self.run_script({"date": "2026-12-21", "usd": {"npr": 147.95}})
        self.assertEqual(data["usd"]["npr"], 147.95)
        self.assertNotIn("xau", data)


if __name__ == "__main__":
    unittest.main()
