// Opens every page of the built documentation in Chromium and fails on a page error or a console error.
// node docs/draft/_tools/smoke.cjs SITE_DIR [MAXIMA_RUNTIME_DIR]
// The site is served at /ctm-assessment/docs/ and the shared Maxima runtime at /ctm-assessment/runtime/maxima-<hash>/ (the hash of
// the staged package.json, as on the published site). Python, KaTeX and JSXGraph come from jsDelivr, as for readers.
// Two runs:
//   1. The server sends the cross-origin isolation headers itself (COOP/COEP), as a server that is set up for it would.
//   2. The server sends no such header, as GitHub Pages does. A page that needs isolation (it loads coi-serviceworker.js)
//      must then become isolated by its own service worker, and run without errors after that: this is the path readers get.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { chromium, errors } = require('playwright');

const [site, runtime] = process.argv.slice(2).map(p => p && path.resolve(p));
if (!site) { console.error('usage: smoke.cjs SITE_DIR [MAXIMA_RUNTIME_DIR]'); process.exit(2); }
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.wasm': 'application/wasm', '.png': 'image/png', '.svg': 'image/svg+xml', '.yml': 'text/plain' };
// The runtime folder is named by the content of the package, as tools/ci/assemble-pages.py and _tools/build.py name it.
function runtimeName(folder) {
  const file = path.join(folder, 'package.json');
  if (!fs.existsSync(file)) throw new Error('the Maxima runtime folder has no package.json: ' + folder);
  return 'maxima-' + crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex').slice(0, 16);
}
const MOUNTS = [['/ctm-assessment/docs/', site], runtime ? ['/ctm-assessment/runtime/' + runtimeName(runtime) + '/', runtime] : null].filter(Boolean);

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

function serve(isolationHeaders) {
  const server = http.createServer((req, res) => {
    const file = resolve(req.url);
    if (!file || !fs.existsSync(file)) { res.writeHead(404); res.end('not found'); return; }
    const headers = { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream' };
    if (isolationHeaders) Object.assign(headers, { 'cross-origin-opener-policy': 'same-origin', 'cross-origin-embedder-policy': 'credentialless' });
    res.writeHead(200, headers);
    fs.createReadStream(file).pipe(res);
  }).listen(0, '127.0.0.1');
  return new Promise(r => server.once('listening', () => r(server)));
}

// The worker can replace the document while the first visit is still loading. Wait for the
// document and its registered initial UI (including Monaco and typesetting), even if a page
// keeps fetching in the background. Playwright retries this check across navigations.
async function ready(tab, waitForWorker) {
  await tab.waitForFunction(async worker => {
    if (document.readyState !== 'complete') return false;
    if (worker && !window.crossOriginIsolated) {
      if (globalThis.qpyodideCoiOutcome === 'unavailable') throw Error('coi-serviceworker.js is unavailable');
      await navigator.serviceWorker.ready;
    }
    await globalThis.MathExerciseRuntime?.whenInitialUIReady?.();
    return true;
  }, waitForWorker, { timeout: 90000 });
}

async function visit(tab, url, isolationHeaders) {
  const navigation = { waitUntil: 'commit', timeout: 90000 };
  await tab.goto(url, navigation);
  if (!isolationHeaders) {
    await ready(tab, true);
    // Give the page a chance to reload itself after activation and UI startup.
    // Pages with no automatic reload need a second visit under worker control.
    try {
      await tab.waitForFunction(() => window.crossOriginIsolated, null, { timeout: 3000 });
    } catch (error) {
      if (!(error instanceof errors.TimeoutError)) throw error;
      await tab.reload(navigation);
    }
  }
  await ready(tab, false);
  if (!await tab.evaluate(() => window.crossOriginIsolated)) {
    throw Error(isolationHeaders ? 'the server headers did not isolate the page'
      : 'the page is not cross-origin isolated, even on a second visit, so coi-serviceworker.js did not work');
  }
}

// One pass over the pages. When the server sends no isolation headers, a page that loads coi-serviceworker.js
// must reach window.crossOriginIsolated through it (the worker registers, reloads the page once, and answers with the headers).
async function pass(browser, name, isolationHeaders, pageList) {
  const server = await serve(isolationHeaders);
  const base = 'http://127.0.0.1:' + server.address().port + '/ctm-assessment/docs/';
  const failures = [];
  console.log('--- ' + name);
  for (const page of pageList) {
    const context = await browser.newContext();  // a fresh profile: no worker left over from an earlier page
    const tab = await context.newPage();
    const problems = [];
    tab.on('pageerror', e => problems.push('page error: ' + e.message));
    tab.on('console', m => { if (m.type() === 'error') problems.push('console error: ' + m.text()); });
    tab.on('response', r => {
      // Discard first-visit errors at the start of the replacement document. Clearing
      // them after it loads would hide its own startup errors and missing resources.
      if (!isolationHeaders && r.request().isNavigationRequest() && r.frame() === tab.mainFrame()) problems.length = 0;
      if (r.status() >= 400 && r.url().startsWith(base.slice(0, base.indexOf('/ctm')))) problems.push(r.status() + ' ' + r.url());
    });
    try {
      await visit(tab, base + page, isolationHeaders);
      await tab.waitForTimeout(1500);
    } catch (e) { problems.push('did not load: ' + e.message); }
    if (problems.length) failures.push(name + ': ' + page + '\n  ' + problems.join('\n  '));
    console.log((problems.length ? 'FAIL ' : 'ok   ') + page);
    await context.close();
  }
  server.close();
  return failures;
}

(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM_EXECUTABLE || undefined});
  const all = pages(site).sort();
  const failures = await pass(browser, 'with COOP/COEP sent by the server', true, all);
  // Pages that load the worker: the ones that need isolation.
  const needing = all.filter(p => /<script[^>]+src="[^"]*coi-serviceworker\.js"/.test(fs.readFileSync(path.join(site, p), 'utf8')));
  if (needing.length) failures.push(...await pass(browser, 'no COOP/COEP from the server: coi-serviceworker.js has to do it', false, needing));
  else console.log('No page loads coi-serviceworker.js: the run without server headers is skipped.');
  await browser.close();
  if (failures.length) { console.error('\n' + failures.join('\n')); process.exit(1); }
})();
