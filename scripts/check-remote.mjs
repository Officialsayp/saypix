import assert from 'node:assert/strict';

const baseUrl = process.argv[2];
if (!baseUrl) throw new Error('Usage: node scripts/check-remote.mjs https://origin.example.com');
const origin = new URL(baseUrl).origin;

async function get(path, options = {}) {
  const response = await fetch(`${origin}${path}`, { redirect: 'manual', ...options });
  assert.ok(response.ok, `${path}: expected success, got ${response.status}`);
  return response;
}

assert.equal((await get('/_health')).status, 200, 'health check failed');
await get('/robots.txt');
await get('/sitemap.xml');
const llmsResponse = await get('/llms.txt');
assert.match(llmsResponse.headers.get('content-type') || '', /^text\/plain(?:;|$)/i, 'llms.txt MIME');
const llms = await llmsResponse.text();
const isOriginHost = new URL(origin).hostname === 'origin.maxzolotoy.com';

for (const lang of ['ru', 'en']) {
  const response = await get(`/${lang}/`);
  assert.match(response.headers.get('cache-control') || '', /max-age=0|no-cache/, `/${lang}/: HTML must revalidate`);
  const html = await response.text();
  assert.match(html, new RegExp(`<html lang="${lang}"`), `/${lang}/: wrong language`);
  assert.match(html, new RegExp(`<main id="main-${lang}">`), `/${lang}/: missing prerendered content`);

  const markdownPath = `/${lang}/index.md`;
  const markdownUrl = `https://maxzolotoy.com${markdownPath}`;
  const canonical = `<https://maxzolotoy.com/${lang}/>; rel="canonical"`;
  assert.ok(llms.includes(markdownUrl), markdownPath + ': missing llms.txt entry');
  assert.ok(html.includes('rel="alternate" type="text/markdown" href="' + markdownUrl + '"'), markdownPath + ': missing HTML discovery');
  for (const method of ['GET', 'HEAD']) {
    const markdown = await get(markdownPath, { method });
    assert.equal(markdown.status, 200, markdownPath + ': unexpected status');
    assert.equal(markdown.headers.get('content-type'), 'text/markdown; charset=utf-8', markdownPath + ': MIME');
    assert.equal(markdown.headers.get('link'), canonical, markdownPath + ': canonical');
    assert.match(markdown.headers.get('cache-control') || '', /max-age=0|no-cache/, markdownPath + ': must revalidate');
    if (isOriginHost) assert.match(markdown.headers.get('x-robots-tag') || '', /noindex/i, markdownPath + ': origin must remain noindex');
    if (method === 'GET') assert.match(await markdown.text(), /^# /, markdownPath + ': empty or invalid Markdown');
    else assert.equal((await markdown.arrayBuffer()).byteLength, 0, markdownPath + ': HEAD must not contain a body');
  }
  const assetPaths = [...new Set(
    [...html.matchAll(/(?:href|src|data-curtain-fragment)="(\/assets\/[^"]+)"/g)]
      .map(match => match[1].split('#')[0]),
  )];
  assert.equal(assetPaths.length, 4, `/${lang}/: expected four referenced assets`);
  for (const assetPath of assetPaths) {
    const assetResponse = await get(assetPath);
    assert.match(assetResponse.headers.get('cache-control') || '', /immutable/, `${assetPath}: missing immutable cache policy`);
    assert.ok((await assetResponse.arrayBuffer()).byteLength > 0, `${assetPath}: empty or truncated asset`);
  }
}

const rootEnResponse = await fetch(
  `${origin}/?source=remote-smoke`,
  {
    redirect: 'manual',
    headers: {
      'Accept-Language': 'en-US,en;q=0.9',
    },
  },
);

assert.equal(rootEnResponse.status, 302, '/: expected 302 for language routing');

const rootEnLocation = new URL(rootEnResponse.headers.get('location'), origin);

assert.equal(
  `${rootEnLocation.pathname}${rootEnLocation.search}`,
  '/en/?source=remote-smoke',
  '/: EN redirect lost path or query',
);

const rootRuResponse = await fetch(
  `${origin}/?source=remote-smoke`,
  {
    redirect: 'manual',
    headers: {
      'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.8',
    },
  },
);

assert.equal(rootRuResponse.status, 302, '/: expected 302 for language routing');

const rootRuLocation = new URL(rootRuResponse.headers.get('location'), origin);

assert.equal(
  `${rootRuLocation.pathname}${rootRuLocation.search}`,
  '/ru/?source=remote-smoke',
  '/: RU redirect lost path or query',
);

for (const [path, expected] of [
  ['/ru', '/ru/'],
  ['/en', '/en/'],
]) {
  const response = await fetch(
    `${origin}${path}?source=remote-smoke`,
    { redirect: 'manual' },
  );

  assert.equal(response.status, 308, `${path}: expected 308`);

  const location = new URL(response.headers.get('location'), origin);

  assert.equal(
    `${location.pathname}${location.search}`,
    `${expected}?source=remote-smoke`,
    `${path}: redirect lost path or query`,
  );
}

console.log(`Remote smoke checks passed for ${origin}.`);
