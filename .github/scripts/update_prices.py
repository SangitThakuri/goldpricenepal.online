"""
Called by update-prices.yml after a successful FENEGOSIDA scrape.
Reads env vars: GOLD, SILVER, GOLD_PREV, SILVER_PREV, DATE, RATE_DATE,
PREV_RATE_DATE, TIMESTAMP
Writes: data/prices.json (with prev-day fields), data/history.json
"""
import glob
import json
import os
import re
import sys
from datetime import datetime

gold        = int(os.environ['GOLD'])
silver      = int(os.environ['SILVER'])
gold_prev_api   = int(os.environ.get('GOLD_PREV') or 0)
silver_prev_api = int(os.environ.get('SILVER_PREV') or 0)
date        = os.environ['DATE']
# FENEGOSIDA publishes once daily ~10:35 NPT. Its rate date can be a day
# behind the runner clock (e.g. early morning before that day's publication),
# so history/meta must use the published date, not the fetch date.
rate_date   = os.environ.get('RATE_DATE') or date
prev_rate_date = os.environ.get('PREV_RATE_DATE', '')
timestamp = os.environ['TIMESTAMP']
hist_path  = 'data/history.json'
price_path = 'data/prices.json'
TOLA_GRAMS = 11.664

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

# Most-recent entry strictly before today → yesterday's FENEGOSIDA price.
# The API's own "yesterday" value is preferred: history has gaps (no weekend
# rows), so a history-derived prev can be several days old and wrong.
prev_entries = sorted([h for h in history if h.get('date', '') < rate_date], key=lambda x: x['date'])
prev        = prev_entries[-1] if prev_entries else {}
gold_prev   = gold_prev_api if 50000 <= gold_prev_api <= 700000 else prev.get('gold24k', 0)
silver_prev = silver_prev_api if 500 <= silver_prev_api <= 50000 else prev.get('silver', 0)

# prices.json — include prev-day so frontend never needs external CDN for change pill.
# Only write when a value actually changes: a timestamp-only rewrite would make
# every 4h run commit and trigger a Cloudflare deploy for no new rate.
try:
    with open(price_path) as f:
        old_prices = json.load(f)
except Exception:
    old_prices = {}

price_values = {
    'gold24kTola':     gold,
    'silverTola':      silver,
    'gold24kTolaPrev': gold_prev,
    'silverTolaPrev':  silver_prev,
}
prices_changed = any(old_prices.get(k) != v for k, v in price_values.items())
if prices_changed:
    with open(price_path, 'w') as f:
        json.dump({**price_values, 'updatedAt': timestamp}, f, separators=(',', ':'))
    print(f'prices.json: gold={gold} (prev={gold_prev}), silver={silver} (prev={silver_prev})')
else:
    print(f'prices.json unchanged (gold={gold}, silver={silver}) — skipping write')

# history.json — drop rows dated after the published rate (written by the old
# clock-based logic), backfill the API's previous-day row, upsert this one.
new_history = [h for h in history if h.get('date', '') <= rate_date]
if prev_rate_date and prev_rate_date < rate_date and 50000 <= gold_prev <= 700000:
    new_history = [h for h in new_history if h.get('date') != prev_rate_date]
    new_history.append({'date': prev_rate_date, 'gold24k': gold_prev, 'silver': silver_prev})
new_history = [h for h in new_history if h.get('date') != rate_date]
new_history.append({'date': rate_date, 'gold24k': gold, 'silver': silver})
new_history.sort(key=lambda x: x['date'])
new_history = new_history[-730:]

try:
    with open(hist_path) as f:
        old_history = json.load(f)
except Exception:
    old_history = None
history_changed = new_history != old_history
if history_changed:
    with open(hist_path, 'w') as f:
        json.dump(new_history, f, separators=(',', ':'))
    print(f'history.json: {len(new_history)} records, latest={new_history[-1]}')
else:
    print('history.json unchanged — skipping write')

if not (prices_changed or history_changed):
    print('No data changed — skipping HTML re-render')
    sys.exit(0)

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

# ── Server-render prices into static HTML ────────────────────────────────
# Crawlers that do not execute JavaScript should still see real numbers.
def money(v):
    return f'{int(round(v)):,}'


def gram(v):
    return money(v / TOLA_GRAMS)


values = {
    '24k-tola':   'NPR ' + money(gold),
    '22k-tola':   'NPR ' + money(gold * 22 / 24),
    '18k-tola':   'NPR ' + money(gold * 18 / 24),
    '14k-tola':   'NPR ' + money(gold * 14 / 24),
    '24k-gram':   'NPR ' + gram(gold) + '/g',
    '22k-gram':   'NPR ' + gram(gold * 22 / 24) + '/g',
    '18k-gram':   'NPR ' + gram(gold * 18 / 24) + '/g',
    '14k-tola':   'NPR ' + money(gold * 14 / 24),
    '14k-gram':   'NPR ' + gram(gold * 14 / 24) + '/g',
    'silver-tola':'NPR ' + money(silver),
    'silver-gram':'NPR ' + gram(silver) + '/g',
    'yesterday':  money(gold_prev),
}
for _k in ('24k','22k','18k','14k'):
    values[f'{_k}-10g'] = 'NPR ' + money(gold * int(_k.rstrip('k')) / 24 / TOLA_GRAMS * 10)
    values[f'{_k}-5g']  = 'NPR ' + money(gold * int(_k.rstrip('k')) / 24 / TOLA_GRAMS * 5)
values['silver-10g'] = 'NPR ' + money(silver / TOLA_GRAMS * 10)
values['silver-5g']  = 'NPR ' + money(silver / TOLA_GRAMS * 5)
id_values = dict(values)
id_values.update({
    'price-24k':   values['24k-tola'],
    'price-22k':   values['22k-tola'],
    'price-18k':   values['18k-tola'],
    'price-24k-gram': values['24k-gram'],
    'price-22k-gram': values['22k-gram'],
    'price-18k-gram': values['18k-gram'],
    'hero-silver-tola': values['silver-tola'],
    'hero-silver-gram': values['silver-gram'],
    'silver-price': values['silver-tola'] + '/tola',
    'stat-24k-tola': money(gold),
    'stat-22k-tola': money(gold * 22 / 24),
    'stat-silver-tola': money(silver),
    'stat-yesterday': money(gold_prev),
    'ticker-gold': values['24k-tola'] + '/tola',
    'ticker-22k':  values['22k-tola'] + '/tola',
    'ticker-silver': values['silver-tola'] + '/tola',
})
for k in ('24k','22k','18k','14k'):
    ratio = int(k.rstrip('k')) / 24
    id_values[f'tbl-{k}-tola'] = values[f'{k}-tola']
    id_values[f'tbl-{k}-gram'] = values[f'{k}-gram']
    id_values[f'tbl-{k}-10g']  = 'NPR ' + money(gold * ratio / TOLA_GRAMS * 10)
id_values['tbl-silver-tola'] = values['silver-tola']
id_values['tbl-silver-gram'] = 'NPR ' + gram(silver)
id_values['tbl-silver-10g']  = 'NPR ' + money(silver / TOLA_GRAMS * 10)

date_label = datetime.strptime(rate_date, '%Y-%m-%d').strftime('%b %d, %Y')
titles = {
    'index.html': f"Today's Gold Price in Nepal | 24K NPR {money(gold)}/Tola",
    '24k-gold-price-nepal.html': f"24K Gold Price in Nepal Today | NPR {money(gold)}/Tola",
    '22k-gold-price-nepal.html': f"22K Tejabi Gold Price in Nepal | NPR {money(gold * 22 / 24)}/Tola",
    'silver-price-nepal.html': f"Silver Price in Nepal Today | NPR {money(silver)}/Tola",
}
descriptions = {
    'index.html': (f"Today's gold price in Nepal ({date_label}): 24K NPR {money(gold)}/tola, "
                   f"22K NPR {money(gold * 22 / 24)}/tola, silver NPR {money(silver)}/tola. "
                   "Official FENEGOSIDA rate with free calculator."),
    '24k-gold-price-nepal.html': (f"24K fine gold in Nepal today ({date_label}): NPR {money(gold)}/tola, "
                                  f"NPR {gram(gold)}/gram. Official FENEGOSIDA rate with calculator."),
    '22k-gold-price-nepal.html': (f"22K tejabi gold in Nepal today ({date_label}): NPR {money(gold * 22 / 24)}/tola, "
                                  f"NPR {gram(gold * 22 / 24)}/gram. Official FENEGOSIDA rate."),
    'silver-price-nepal.html': (f"Silver price in Nepal today ({date_label}): NPR {money(silver)}/tola, "
                                f"NPR {gram(silver)}/gram. Official FENEGOSIDA silver rate."),
}
for city in ('kathmandu','pokhara','birgunj','biratnagar','butwal'):
    f = f'gold-price-{city}.html'
    titles[f] = f"Gold Price in {city.title()} Today | 24K NPR {money(gold)}/Tola"
    descriptions[f] = (f"Today's gold price in {city.title()}, Nepal ({date_label}): 24K NPR {money(gold)}/tola, "
                       f"22K NPR {money(gold * 22 / 24)}/tola. Official FENEGOSIDA rate.")

for page in glob.glob('*.html') + glob.glob('blog/*.html') + glob.glob('ne/*.html'):
    with open(page, encoding='utf-8') as f:
        html_text = f.read()
    original = html_text

    # elements addressed by id
    for key, text in id_values.items():
        if not text: continue
        pat = re.compile(r'(<[a-zA-Z][^>]*\bid="' + re.escape(key) + r'"[^>]*>)[^<]*(</[a-zA-Z][^>]*>)')
        html_text = pat.sub(lambda m, t=text: m.group(1) + t + m.group(2), html_text)

    # explicit inline spans in article copy
    for key, text in values.items():
        pat = re.compile(r'(<span[^>]*\bdata-price="' + re.escape(key) + r'"[^>]*>)[^<]*(</span>)')
        html_text = pat.sub(lambda m, t=text: m.group(1) + t + m.group(2), html_text)

    if page in titles:
        html_text = re.sub(r'<title>.*?</title>', '<title>' + titles[page] + '</title>', html_text,
                           count=1, flags=re.S | re.I)
    if page in descriptions:
        escaped = descriptions[page].replace('&', '&amp;').replace('"', '&quot;')
        html_text = re.sub(r'(<meta name="description" content=")[^"]*(")',
                           lambda m: m.group(1) + escaped + m.group(2), html_text, count=1)

    if html_text != original:
        with open(page, 'w', encoding='utf-8') as f:
            f.write(html_text)
print(f'Server-rendered prices and metadata for {date_label}')
