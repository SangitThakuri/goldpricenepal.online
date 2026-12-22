"""
Called by update-prices.yml to bake exchange rates into data/rates.json.
Reads: /tmp/rates_raw.json  (fetched server-side by curl — avoids client CORS)
Writes: data/rates.json in the same structure as the fawazahmed0 CDN API
        so the frontend can switch between local and CDN with zero schema changes.
"""
import json
import os
import sys

RATES_RAW = os.environ.get('RATES_RAW_PATH', '/tmp/rates_raw.json')
XAU_RAW = os.environ.get('XAU_RAW_PATH', '/tmp/xau_raw.json')

try:
    with open(RATES_RAW) as f:
        data = json.load(f)

    usd = data.get('usd', {})
    npr = usd.get('npr', 0)

    if not npr:
        print('No NPR rate in CDN response — keeping existing rates.json')
        sys.exit(0)

    # Same structure as fawazahmed0 API, plus a baked XAU spot price so the
    # "Intl Gold" widget works even when the browser's CDN request is blocked.
    output = {'date': data.get('date', ''), 'usd': usd}
    try:
        with open(XAU_RAW) as f:
            xau = json.load(f).get('xau', {})
        if xau.get('usd'):
            output['xau'] = {'usd': xau['usd']}
    except Exception as e:
        print(f'XAU spot price not baked into rates.json: {e}')

    # Skip timestamp-free no-ops: rewriting an identical file would commit
    # and deploy the site again without any visible change.
    try:
        with open('data/rates.json') as f:
            old = json.load(f)
    except Exception:
        old = {}

    same = old.get('date') == output['date'] and old.get('usd', {}).get('npr') == npr
    same = same and old.get('xau', {}).get('usd') == output.get('xau', {}).get('usd')
    if same:
        print('rates.json unchanged — skipping write')
    else:
        with open('data/rates.json', 'w') as f:
            json.dump(output, f, separators=(',', ':'))
        print(f"rates.json: npr={npr:.4f}, {len(usd)} currencies, xau={output.get('xau', {}).get('usd', '—')}, date={data.get('date', '')}")

except Exception as e:
    print(f'rates.json update skipped: {e}')
