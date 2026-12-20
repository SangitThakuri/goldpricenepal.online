"""
Called by update-prices.yml after a successful FENEGOSIDA scrape.
Reads env vars: GOLD, SILVER, DATE, TIMESTAMP
Writes: data/prices.json (with prev-day fields), data/history.json
"""
import glob
import json
import os
import re
import sys
from datetime import datetime

gold      = int(os.environ['GOLD'])
silver    = int(os.environ['SILVER'])
date      = os.environ['DATE']
timestamp = os.environ['TIMESTAMP']
hist_path  = 'data/history.json'
price_path = 'data/prices.json'

# Refuse implausible values instead of persisting garbage (e.g. the API
# occasionally returns a placeholder of 1 for gold when the market is closed).
if not (50000 <= gold <= 700000):
    sys.exit(f'Refusing to write implausible gold price: {gold}')
if not (500 <= silver <= 50000):
    print(f'Ignoring implausible silver price: {silver}')
    silver = 0

try:
    with open(hist_path) as f:
        history = json.load(f)
except Exception:
    history = []

# Ignore corrupt historical rows when picking yesterday's price
history = [h for h in history if 50000 <= int(h.get('gold24k', 0) or 0) <= 700000]

# Most-recent entry strictly before today → yesterday's FENEGOSIDA price
prev_entries = sorted([h for h in history if h.get('date', '') < date], key=lambda x: x['date'])
prev        = prev_entries[-1] if prev_entries else {}
gold_prev   = prev.get('gold24k', 0)
silver_prev = prev.get('silver',  0)

# prices.json — include prev-day so frontend never needs external CDN for change pill
prices_data = {
    'gold24kTola':     gold,
    'silverTola':      silver,
    'gold24kTolaPrev': gold_prev,
    'silverTolaPrev':  silver_prev,
    'updatedAt':       timestamp,
}
with open(price_path, 'w') as f:
    json.dump(prices_data, f, separators=(',', ':'))
print(f'prices.json: gold={gold} (prev={gold_prev}), silver={silver} (prev={silver_prev})')

# history.json — upsert today, keep newest 730 days
history = [h for h in history if h.get('date') != date]
history.append({'date': date, 'gold24k': gold, 'silver': silver})
history.sort(key=lambda x: x['date'])
history = history[-730:]
with open(hist_path, 'w') as f:
    json.dump(history, f, separators=(',', ':'))
print(f'history.json: {len(history)} records, latest={history[-1]}')

# Bake a human-readable update date into static HTML so crawlers see a real
# timestamp even before JavaScript runs. JS still replaces it with local time.
updated_label = datetime.strptime(timestamp, '%Y-%m-%dT%H:%M:%SZ').strftime('%b %d, %Y')
for page in glob.glob('*.html') + glob.glob('blog/*.html') + glob.glob('ne/*.html'):
    with open(page, encoding='utf-8') as f:
        html_text = f.read()
    patched = re.sub(
        r'(<[^>]*class="last-updated-time"[^>]*>)[^<]*(</span>)',
        lambda m: m.group(1) + updated_label + m.group(2),
        html_text,
    )
    if patched != html_text:
        with open(page, 'w', encoding='utf-8') as f:
            f.write(patched)
print(f'Static update timestamps set to {updated_label}')
