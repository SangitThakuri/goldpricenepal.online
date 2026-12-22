#!/usr/bin/env python3
"""
Verify the scraper actually persisted the rate it fetched.

The Dec 2026 outage was silent: the scraper exited 0 while skipping every
update, so all scheduled runs were green despite 3-day-old prices. Comparing
the fetched rate (written to /tmp by fetch_prices.py) against data/prices.json
catches that immediately, and — unlike an age check — lets no-op runs stay
green without rewriting a timestamp (which would trigger a needless deploy).

Falls back to a 30h age check when no fetch status is available.
"""
import json
import os
import sys
from datetime import datetime, timezone

MAX_AGE_HOURS = int(os.environ.get("MAX_PRICE_AGE_HOURS", "30"))
STATUS_PATH = os.environ.get("FETCH_STATUS_PATH", "/tmp/gpn_fetch_status.json")


def _read(path):
    try:
        with open(path) as fh:
            return json.load(fh)
    except Exception:
        return None


def _age_check(prices):
    try:
        updated = datetime.strptime(prices["updatedAt"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
        age_hours = (datetime.now(timezone.utc) - updated).total_seconds() / 3600
    except Exception as exc:
        print(f"::error::Cannot verify price freshness: {exc}")
        return 1
    if age_hours > MAX_AGE_HOURS:
        print(
            f"::error::Gold price data is {age_hours:.1f}h old "
            f"(limit {MAX_AGE_HOURS}h) — the scraper is not updating prices"
        )
        return 1
    print(f"Price data fresh by age: {age_hours:.1f}h old, 24K NPR {prices.get('gold24kTola')}")
    return 0


def main():
    prices = _read("data/prices.json")
    if prices is None:
        print("::error::Cannot read data/prices.json")
        return 1

    status = _read(STATUS_PATH)
    if status is None:
        print("No fetch status available — falling back to age check")
        return _age_check(prices)

    if not status.get("ok"):
        print(f"::error::FENEGOSIDA fetch did not produce a usable rate: {status.get('reason')}")
        return 1

    gold = status.get("gold") or 0
    silver = status.get("silver") or 0
    if gold and gold != prices.get("gold24kTola"):
        print(
            f"::error::Rate drift — API reports 24K NPR {gold} but prices.json "
            f"has {prices.get('gold24kTola')}; the scraper did not persist it"
        )
        return 1
    if silver and silver != prices.get("silverTola"):
        print(
            f"::error::Rate drift — API reports silver NPR {silver} but prices.json "
            f"has {prices.get('silverTola')}"
        )
        return 1

    print(
        f"Price data verified: 24K NPR {gold} / silver NPR {silver} "
        f"matches published rate {status.get('rate_date', '?')}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
