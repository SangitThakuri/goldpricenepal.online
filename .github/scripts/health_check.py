#!/usr/bin/env python3
"""
Synthetic check of the live site: fail if the deployed page disagrees with
data/prices.json, or if the published price is too old.

A green deploy workflow only proves files were uploaded — this catches stale
Cloudflare caches, partial deploys, and prices that stopped updating.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

SITE_URL = os.environ.get("SITE_URL", "https://goldpricenepal.online").rstrip("/")
MAX_AGE_HOURS = int(os.environ.get("MAX_PRICE_AGE_HOURS", "30"))
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; GoldPriceNepal-health/1.0)"}


def get(path):
    url = f"{SITE_URL}{path}?v={int(datetime.now(timezone.utc).timestamp())}"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as response:
        return response.read().decode("utf-8", "replace")


def fail(message):
    print(f"::error::{message}")
    return 1


def main():
    try:
        prices = json.loads(get("/data/prices.json"))
        home = get("/")
        rates = json.loads(get("/data/rates.json"))
    except Exception as exc:
        return fail(f"Live site is unreachable or returned invalid data: {exc}")

    gold = prices.get("gold24kTola") or 0
    silver = prices.get("silverTola") or 0
    if not 50000 <= gold <= 700000:
        return fail(f"Implausible live gold price: {gold}")

    try:
        updated = datetime.strptime(prices["updatedAt"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
        age = (datetime.now(timezone.utc) - updated).total_seconds() / 3600
    except Exception as exc:
        return fail(f"Invalid updatedAt in live prices.json: {exc}")
    if age > MAX_AGE_HOURS:
        return fail(f"Live price is {age:.1f}h old (limit {MAX_AGE_HOURS}h)")

    rendered_gold = f'id="price-24k">NPR {gold:,}'
    rendered_silver = f'id="hero-silver-tola">NPR {silver:,}'
    if rendered_gold not in home:
        return fail(f"Home page does not render the live 24K price ({gold:,}) — stale cache or partial deploy?")
    if rendered_silver not in home:
        return fail(f"Home page does not render the live silver price ({silver:,})")

    npr = (rates.get("usd") or {}).get("npr") or 0
    if not npr:
        return fail("Live rates.json has no USD/NPR rate")

    print(
        f"Live site healthy: 24K NPR {gold:,}/tola, silver NPR {silver:,}/tola, "
        f"price {age:.1f}h old, USD/NPR {npr:.2f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
