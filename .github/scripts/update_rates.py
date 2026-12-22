"""
Called by update-prices.yml to bake exchange rates into data/rates.json.
Reads: /tmp/rates_raw.json  (fetched server-side by curl — avoids client CORS)
Writes: data/rates.json in the same structure as the fawazahmed0 CDN API
        so the frontend can switch between local and CDN with zero schema changes.
"""
import json
import sys

try:
    with open('/tmp/rates_raw.json') as f:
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
        with open('/tmp/xau_raw.json') as f:
            xau = json.load(f).get('xau', {})
        if xau.get('usd'):
            output['xau'] = {'usd': xau['usd']}
    except Exception as e:
        print(f'XAU spot price not baked into rates.json: {e}')

    with open('data/rates.json', 'w') as f:
        json.dump(output, f, separators=(',', ':'))

    print(f"rates.json: npr={npr:.4f}, {len(usd)} currencies, xau={output.get('xau', {}).get('usd', '—')}, date={data.get('date', '')}")

except Exception as e:
    print(f'rates.json update skipped: {e}')
