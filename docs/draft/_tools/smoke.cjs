// Opens every page of the built documentation in Chromium and fails on a page error or a console error.
// node docs/draft/_tools/smoke.cjs SITE_DIR [MAXIMA_RUNTIME_DIR]
// The site is served at /ctm-assessment/docs/ and the shared Maxima runtime at /ctm-assessment/runtime/maxima-runtime-v4/,
// the same paths as on the published site. Python, KaTeX and JSXGraph come from jsDelivr, as for readers.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const [site, runtime] = process.argv.slice(2).map(p => p && path.resolve(p));
if (!site) { console.error('usage: smoke.cjs SITE_DIR [MAXIMA_RUNTIME_DIR]'); process.exit(2); }
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.wasm': 'application/wasm', '.png': 'image/png', '.svg': 'image/svg+xml', '.yml': 'text/plain' };
const MOUNTS = [['/ctm-assessment/docs/', site], ['/ctm-assessment/runtime/maxima-runtime-v4/', runtime]].filter(m => m[1]);

function resolve(url) {
  const pathname = decodeURIComponent(new URL(url, 'http://x').pathname);
  for (const [prefix, root] of MOUNTS) {
    if (!pathname.startsWith(prefix)) continue;
    const file = path.resolve(root, pathname.slice(prefix.length) || 'index.html');
    if (file !== root && !file.startsWith(root + path.sep)) return null;
    return fs.existsSync(file) && fs.statSync(file).isDirectory() ? path.join(file, 'index.html') : file;
  }
  return null;
}
function pages(dir, found = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) pages(full, found); else if (entry.name.endsWith('.html')) found.push(path.relative(site, full));
  }
  return found;
}

(async () => {
  const server = http.createServer((req, res) => {
    const file = resolve(req.url);
    if (!file || !fs.existsSync(file)) { res.writeHead(404); res.end('not found'); return; }
    res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream', 'cross-origin-opener-policy': 'same-origin', 'cross-origin-embedder-policy': 'credentialless' });
    fs.createReadStream(file).pipe(res);
  }).listen(0, '127.0.0.1');
  await new Promise(r => server.once('listening', r));
  const base = 'http://127.0.0.1:' + server.address().port + '/ctm-assessment/docs/';
  const browser = await chromium.launch();
  const failures = [];
  for (const page of pages(site).sort()) {
    const tab = await browser.newPage();
    const problems = [];
    tab.on('pageerror', e => problems.push('page error: ' + e.message));
    tab.on('console', m => { if (m.type() === 'error') problems.push('console error: ' + m.text()); });
    tab.on('response', r => { if (r.status() >= 400 && r.url().startsWith(base.slice(0, base.indexOf('/ctm')))) problems.push(r.status() + ' ' + r.url()); });
    try {
      await tab.goto(base + page, { waitUntil: 'networkidle', timeout: 90000 });
      await tab.waitForTimeout(1500);
    } catch (e) { problems.push('did not load: ' + e.message); }
    if (problems.length) failures.push(page + '\n  ' + problems.join('\n  '));
    console.log((problems.length ? 'FAIL ' : 'ok   ') + page);
    await tab.close();
  }
  await browser.close();
  server.close();
  if (failures.length) { console.error('\n' + failures.join('\n')); process.exit(1); }
})();
