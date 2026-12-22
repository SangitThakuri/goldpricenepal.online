"""Regression tests for the FENEGOSIDA scraper and freshness guard.

Run with: python3 -m unittest discover -s tests -v
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, ".github", "scripts")
sys.path.insert(0, SCRIPTS)

from fetch_prices import _int, parse_rates, parse_rate_dates  # noqa: E402


def item(rate_type, today, yesterday=0):
    return {
        "rateType": rate_type,
        "todayBaseRatePerGram": today,
        "yestardayBaseRatePerGram": yesterday,
    }


class ParseRatesTests(unittest.TestCase):
    def test_fine_gold_wins_over_tejabi_placeholder(self):
        """The Dec 2026 bug: 'तेजाबी सुन' (value 1) overwrote the real rate."""
        data = [
            item("छापावाल सुन (१ तोला)", 248100.00, 248200.00),
            item("तेजाबी सुन(१ तोला)", 1.00, 1.00),
        ]
        self.assertEqual(parse_rates(data), (248100, 248200, 0, 0))

    def test_fine_gold_and_silver_with_previous_day(self):
        data = [
            item("छापावाल सुन (१० ग्राम)", 212705.00, 212790.00),
            item("छापावाल सुन (१ तोला)", 248100.00, 248200.00),
            item("असली चाँदी दर (१० ग्राम)", 2700.50, 2692.00),
            item("असली चाँदी दर (१ तोला)", 3150.00, 3140.00),
            item("तेजाबी सुन( १० ग्राम )", 1.00, 1.00),
            item("तेजाबी सुन(१ तोला)", 1.00, 1.00),
        ]
        self.assertEqual(parse_rates(data), (248100, 248200, 3150, 3140))

    def test_placeholder_only_returns_zero(self):
        data = [item("तेजाबी सुन(१ तोला)", 1.00, 1.00)]
        self.assertEqual(parse_rates(data)[0], 0)

    def test_nulls_and_missing_fields_are_safe(self):
        data = [
            {"rateType": "छापावाल सुन (१ तोला)", "todayBaseRatePerGram": None},
            {"rateType": "असली चाँदी दर (१ तोला)"},
            None,
        ]
        self.assertEqual(parse_rates(data), (0, 0, 0, 0))

    def test_int_helper(self):
        self.assertEqual(_int("248100.00"), 248100)
        self.assertEqual(_int(None), 0)
        self.assertEqual(_int("n/a"), 0)
        self.assertEqual(_int(3150), 3150)


class RateDateTests(unittest.TestCase):
    def test_utc_published_at_converts_to_nepal_date(self):
        data = [item("छापावाल सुन (१ तोला)", 248100)]
        data[0]["todayDate"] = "2026-12-21T04:50:41.922+00:00"
        data[0]["yestardayDate"] = "2026-12-20T04:41:08.22+00:00"
        self.assertEqual(parse_rate_dates(data), ("2026-12-21", "2026-12-20"))

    def test_late_evening_utc_rolls_to_next_nepal_day(self):
        data = [item("छापावाल सुन (१ तोला)", 248100)]
        data[0]["todayDate"] = "2026-12-21T20:30:00+00:00"
        self.assertEqual(parse_rate_dates(data)[0], "2026-12-22")

    def test_missing_dates_are_safe(self):
        self.assertEqual(parse_rate_dates([item("छापावाल सुन (१ तोला)", 1)]), ("", ""))
        self.assertEqual(parse_rate_dates([]), ("", ""))


class FreshnessTests(unittest.TestCase):
    def run_check(self, updated_at, max_age):
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "data"))
            with open(os.path.join(tmp, "data", "prices.json"), "w") as fh:
                json.dump({"gold24kTola": 248100, "updatedAt": updated_at}, fh)
            env = {
                **os.environ,
                "MAX_PRICE_AGE_HOURS": str(max_age),
                "FETCH_STATUS_PATH": os.path.join(tmp, "no-status.json"),
            }
            return subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "check_freshness.py")],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
            )

    def stamp(self, hours_ago):
        t = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
        return t.strftime("%Y-%m-%dT%H:%M:%SZ")

    def test_fresh_data_passes(self):
        result = self.run_check(self.stamp(2), 30)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_stale_data_fails(self):
        result = self.run_check(self.stamp(72), 30)
        self.assertEqual(result.returncode, 1)
        self.assertIn("gold price data is", result.stdout.lower())

    def test_missing_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "FETCH_STATUS_PATH": os.path.join(tmp, "no-status.json")}
            result = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "check_freshness.py")],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1)


class FetchStatusTests(unittest.TestCase):
    def run_check(self, prices, status):
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "data"))
            status_path = os.path.join(tmp, "status.json")
            with open(os.path.join(tmp, "data", "prices.json"), "w") as fh:
                json.dump(prices, fh)
            with open(status_path, "w") as fh:
                json.dump(status, fh)
            env = {**os.environ, "FETCH_STATUS_PATH": status_path}
            return subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "check_freshness.py")],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
            )

    prices = {"gold24kTola": 248100, "silverTola": 3150, "updatedAt": "2020-01-01T00:00:00Z"}
    ok = {"ok": True, "gold": 248100, "silver": 3150, "rate_date": "2026-12-21"}

    def test_matching_rate_passes_even_with_old_timestamp(self):
        result = self.run_check(self.prices, self.ok)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_drifted_gold_fails(self):
        result = self.run_check(self.prices, {**self.ok, "gold": 250000})
        self.assertEqual(result.returncode, 1)
        self.assertIn("rate drift", result.stdout.lower())

    def test_failed_fetch_fails(self):
        result = self.run_check(self.prices, {"ok": False, "reason": "API down"})
        self.assertEqual(result.returncode, 1)
        self.assertIn("api down", result.stdout.lower())


if __name__ == "__main__":
    unittest.main()
