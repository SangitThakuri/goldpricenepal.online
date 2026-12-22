#!/usr/bin/env python3
"""
Fetch FENEGOSIDA's official daily rates and persist them via update_prices.py.

Kept as a standalone module (instead of an inline workflow heredoc) so the
parsing rules can be unit-tested — a bad API row silently froze prices for
three days in Dec 2026.
"""
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

API_URL = "https://api.fenegosida.org/api/website/v1/Dashboard/today"
NPT = timezone(timedelta(hours=5, minutes=45))
# Steps in one GitHub Actions job share /tmp. The freshness check compares the
# fetched rate against what was persisted, instead of relying on a timestamp
# that would force a commit (and a Cloudflare deploy) on every no-op run.
STATUS_PATH = os.environ.get("FETCH_STATUS_PATH", "/tmp/gpn_fetch_status.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; GoldPriceNepal/1.0)",
    "Origin": "https://fenegosida.org",
    "Referer": "https://fenegosida.org/",
}


def _int(value):
    """API sends floats (e.g. 248100.00) and occasionally null/placeholders."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def parse_rates(data):
    """Return (gold, gold_prev, silver, silver_prev) from the API payload.

    Only "छापावाल सुन" is fine/hallmark gold. Matching plain "सुन" would also
    match "तेजाबी सुन", which the API reports as a placeholder of 1 and which
    used to overwrite the real price.
    """
    gold = gold_prev = silver = silver_prev = 0
    for item in data or []:
        if not isinstance(item, dict):
            continue
        rt = item.get("rateType", "") or ""
        val = _int(item.get("todayBaseRatePerGram"))
        pval = _int(item.get("yestardayBaseRatePerGram"))
        if "छापावाल" in rt and "सुन" in rt and "१ तोला" in rt:
            gold, gold_prev = val, pval
        elif "चाँदी" in rt and "१ तोला" in rt:
            silver, silver_prev = val, pval
    return gold, gold_prev, silver, silver_prev


def _nepal_date(value):
    """FENEGOSIDA timestamps are UTC; the published rate is dated in NPT."""
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(NPT).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return ""


def parse_rate_dates(data):
    """Return (published date, previous published date) for the fine-gold row."""
    for item in data or []:
        if not isinstance(item, dict):
            continue
        rt = item.get("rateType", "") or ""
        if "छापावाल" in rt and "सुन" in rt and "१ तोला" in rt:
            return _nepal_date(item.get("todayDate")), _nepal_date(item.get("yestardayDate"))
    return "", ""


def fetch(url=API_URL):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read())


def write_status(ok, **fields):
    payload = {
        "ok": ok,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **fields,
    }
    try:
        with open(STATUS_PATH, "w") as fh:
            json.dump(payload, fh)
    except Exception as exc:
        print(f"Could not write fetch status: {exc}")


def main():
    try:
        data = fetch()
    except Exception as exc:
        write_status(False, reason=f"API fetch failed: {exc}")
        print(f"FENEGOSIDA API fetch failed: {exc} — keeping existing data")
        return 0

    gold, gold_prev, silver, silver_prev = parse_rates(data)
    rate_date, prev_rate_date = parse_rate_dates(data)

    if not 50000 <= gold <= 700000:
        write_status(False, reason=f"Implausible fine-gold rate ({gold})")
        print(f"::warning::Implausible fine-gold rate from API ({gold}) — skipping update")
        return 0
    if silver and not (500 <= silver <= 50000):
        print(f"::warning::Ignoring implausible silver rate ({silver})")
        silver = silver_prev = 0

    # Bad/missing "yesterday" values fall back to history in update_prices.py.
    if gold_prev and not (50000 <= gold_prev <= 700000):
        gold_prev = 0
    if silver_prev and not (500 <= silver_prev <= 50000):
        silver_prev = 0

    print(f"Fetched: gold={gold} (prev={gold_prev}), silver={silver} (prev={silver_prev})")
    write_status(True, gold=gold, silver=silver, rate_date=rate_date)

    now = datetime.now(timezone.utc)
    env = {
        **os.environ,
        "GOLD": str(gold),
        "SILVER": str(silver),
        "GOLD_PREV": str(gold_prev),
        "SILVER_PREV": str(silver_prev),
        "DATE": now.strftime("%Y-%m-%d"),
        "RATE_DATE": rate_date or now.strftime("%Y-%m-%d"),
        "PREV_RATE_DATE": prev_rate_date,
        "TIMESTAMP": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "update_prices.py")
    subprocess.run([sys.executable, script], env=env, check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
