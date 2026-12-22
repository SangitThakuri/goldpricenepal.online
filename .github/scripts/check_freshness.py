#!/usr/bin/env python3
"""
Fail the workflow when published prices have gone stale.

The Dec 2026 outage was silent: the scraper exited 0 while skipping every
update, so all scheduled runs were green despite 3-day-old prices. This check
runs with `if: always()` and fails loudly (GitHub notifies the owner) when the
data is older than MAX_PRICE_AGE_HOURS (default 30h, tolerant of one skipped
publish day).
"""
import json
import os
import sys
from datetime import datetime, timezone

MAX_AGE_HOURS = int(os.environ.get("MAX_PRICE_AGE_HOURS", "30"))


def main():
    try:
        with open("data/prices.json") as fh:
            prices = json.load(fh)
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

    print(f"Price data fresh: {age_hours:.1f}h old, 24K NPR {prices.get('gold24kTola')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
