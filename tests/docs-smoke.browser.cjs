// Exercise the same two visits as the nightly documentation smoke check, entirely on loopback.
const test = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const worker = `
if (typeof window === 'undefined') {
  self.addEventListener('install', () => self.skipWaiting());
  self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
  self.addEventListener('fetch', event => {
    if (event.request.mode !== 'navigate' || event.request.url.endsWith('broken.html')) return;
    event.respondWith(fetch(event.request).then(response => {
      const headers = new Headers(response.headers);
      headers.set('Cross-Origin-Opener-Policy', 'same-origin');
      headers.set('Cross-Origin-Embedder-Policy', 'credentialless');
      return new Response(response.body, {headers});
    }));
  });
} else if (!crossOriginIsolated) {
  navigator.serviceWorker.register(document.currentScript.src).then(() => navigator.serviceWorker.ready).then(() => {
    if (location.pathname.endsWith('first-page.html')) location.reload();
  });
}
`;

function smoke(pages) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'docs-smoke-'));
  try {
    fs.mkdirSync(path.join(dir, 'start'));
    fs.writeFileSync(path.join(dir, 'coi-serviceworker.js'), worker);
    for (const [name, script] of Object.entries(pages)) {
      fs.writeFileSync(path.join(dir, 'start', name), `<!doctype html><link rel="icon" href="data:,">
        <script src="../coi-serviceworker.js"></script><script>${script}</script>`);
    }
    const result = spawnSync(process.execPath, [path.join(__dirname, '../docs/draft/_tools/smoke.cjs'), dir],
      {encoding: 'utf8', timeout: 45000});
    assert.ifError(result.error);
    return result;
  } finally {
    fs.rmSync(dir, {recursive: true, force: true});
  }
}

test('busy pages reach the final document with headers, a worker reload or a second visit', () => {
  const result = smoke({
    'first-page.html': `
      setInterval(() => fetch('../coi-serviceworker.js', {cache: 'no-store'}), 100);
      if (!crossOriginIsolated) console.error('transient first visit');
    `,
    'manual.html': 'if (!crossOriginIsolated) console.error("waiting for second visit");'
  });
  assert.equal(result.status, 0, result.stdout + result.stderr);
  for (const name of ['first-page', 'manual']) {
    assert.equal(result.stdout.split('ok   start/' + name + '.html').length - 1, 2, result.stdout);
  }
});

test('the worker visit still reports startup errors and missing files, and must isolate the page', () => {
  const result = smoke({
    'first-page.html': `
      if (crossOriginIsolated && navigator.serviceWorker.controller) {
        console.error('on the final page');
        fetch('missing.js');
        throw Error('uncaught on reload');
      }
    `,
    'broken.html': ''
  });
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /console error: on the final page/);
  assert.match(result.stderr, /page error: uncaught on reload/);
  assert.match(result.stderr, /404 .*missing\.js/);
  assert.match(result.stderr, /broken\.html[\s\S]+not cross-origin isolated/);
});
