/**
 * Submit the sitemap's URLs to IndexNow (Bing, Yandex, Naver, Seznam).
 *
 * Setup (one time, outside this repo):
 *   1. Generate a key, e.g. `openssl rand -hex 16`.
 *   2. Create a public file at https://goldpricenepal.online/<key>.txt
 *      whose entire contents are the key.
 *   3. Add that key as the GitHub secret INDEXNOW_KEY.
 *
 * If the secret is missing the step exits cleanly, so deploys never fail
 * because indexing is not configured yet.
 */
const key = (process.env.INDEXNOW_KEY || '').trim();

if (!key) {
  console.log('[indexnow] INDEXNOW_KEY not set — skipping submission');
  process.exit(0);
}

const host = 'goldpricenepal.online';
const keyLocation = `https://${host}/${key}.txt`;

try {
  const sitemap = await fetch(`https://${host}/sitemap.xml`).then((r) => {
    if (!r.ok) throw new Error(`sitemap HTTP ${r.status}`);
    return r.text();
  });
  const urlList = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
  if (!urlList.length) throw new Error('no URLs found in sitemap');

  const res = await fetch('https://api.indexnow.org/indexnow', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ host, key, keyLocation, urlList }),
  });

  console.log(`[indexnow] submitted ${urlList.length} URLs — HTTP ${res.status}`);
  if (!res.ok) {
    console.error(`[indexnow] response: ${(await res.text()).slice(0, 300)}`);
    process.exit(1);
  }
} catch (err) {
  console.error(`[indexnow] failed: ${err.message}`);
  process.exit(1);
}
