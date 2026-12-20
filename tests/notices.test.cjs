// NOTICE (no behaviour): every third-party licence text kept in integration/assets-licences/ and every package whose
// licence the offline package records is listed in NOTICE, with the copyright line of the coi-serviceworker text.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ROOT = path.join(__dirname, '..');
const read = file => fs.readFileSync(path.join(ROOT, file), 'utf8');
const notice = read('NOTICE').replace(/\s+/g, ' ');

test('NOTICE names every licence text of integration/assets-licences/', () => {
  const files = fs.readdirSync(path.join(ROOT, 'integration/assets-licences')).filter(name => name.endsWith('.txt'));
  assert.ok(files.length >= 9);
  const group = ['mathjax-newcm-apache.txt', 'gust-font-license.txt', 'lppl-1.3c.txt'];
  for (const name of files) {
    if (group.includes(name)) assert.ok(notice.includes('mathjax-newcm-apache.txt, gust-font-license.txt, lppl-1.3c.txt'), name);
    else assert.ok(notice.includes('integration/assets-licences/' + name), name + ' is not in NOTICE');
  }
});

test('NOTICE lists the pinned archives and the Python packages of the offline package', () => {
  const python = JSON.parse(read('integration/assets-python-licences.json'));
  for (const [name, entry] of Object.entries(python)) assert.ok(notice.includes('- ' + name + ' ' + entry.version + ': ' + entry.licence), name);
  const metadata = JSON.parse(read('integration/assets-board-metadata.json'));
  for (const archive of metadata.archives) assert.ok(notice.includes((archive.npm || archive.id) + ' ' + archive.version), archive.id);
});

test('the coi-serviceworker text is MIT with its copyright line, and NOTICE and the acknowledgements say so', () => {
  const text = read('integration/assets-licences/coi-serviceworker-MIT.txt');
  assert.ok(text.includes('Copyright (c) 2021 Guido Zuidhof') && text.includes('Permission is hereby granted'));
  assert.ok(notice.includes('"Copyright (c) 2021 Guido Zuidhof"'));
  assert.ok(notice.includes('Copyright (C) 2023 Chris Sangwin') && notice.includes('Copyright (C) 2023-2026 James J Balamuta'));
  assert.ok(read('docs/acknowledgements.md').includes('NOTICE'));
});

test('the package ships this NOTICE: the builder step exists, the installed-course test checks it, and NOTICE says where', () => {
  assert.ok(read('scripts/setup-feedback-integration.py').includes('def ship_licence_notices('));
  assert.ok(read('scripts/setup-feedback-integration.py').includes("add(source / 'NOTICE', f'{name}-NOTICE.txt')"));
  assert.ok(read('scripts/test-package.py').includes('ctm-assessment-NOTICE.txt'));
  assert.ok(notice.includes('ship_licence_notices') && notice.includes('ctm-assessment-NOTICE.txt'));
});

test('the Anthropic SDK bundle\'s texts are ctm-libs\' (no copies here), NOTICE names its vendored code and the two borrowed runtime pieces, and the builder carries only the coi text', () => {
  const files = fs.readdirSync(path.join(ROOT, 'integration/assets-licences'));
  assert.deepEqual(files.filter(name => name.startsWith('anthropic-sdk')), []);
  assert.ok(notice.includes('"Copyright (c) 2014, Nathan LaFreniere and other contributors"') && notice.includes('BSD-3-Clause'));
  assert.ok(notice.includes('"Copyright (c) 2017 indgov"') && notice.includes('ISC') && notice.includes('JS-DevTools/host-environment'));
  for (const needle of ['src/internal/decoders/line.ts', "re-implementation of httpx's `LineDecoder`", 'https://github.com/encode/httpx', 'src/internal/shims.ts',
    'stream-utils.ts', 'MattiasBuelens/web-streams-polyfill', 'pull request 122', 'ships no separate notice'])
    assert.ok(notice.includes(needle), needle + ' is not in NOTICE');
  const builder = read('scripts/setup-feedback-integration.py');
  assert.ok(builder.includes("'coi-serviceworker-MIT.txt'") && !builder.includes("'anthropic-sdk-MIT.txt'") && !builder.includes("'anthropic-sdk-qs-BSD-3-Clause.txt'"));
  assert.ok(read('scripts/test-package.py').includes('Nathan LaFreniere'));
});

test('NOTICE names the pinned jsxgraph-quarto commit and the JSXGraph files that its extension folder ships', () => {
  const pin = JSON.parse(read('integration/feedback/repos.json')).repositories.jsxgraph.commit;
  assert.match(pin, /^[0-9a-f]{40}$/);
  assert.ok(notice.includes('jsxgraph/jsxgraph-quarto, commit ' + pin + ' (repos.json)'), 'the pin of repos.json');
  for (const needle of ['resources/js/jsxgraphcore.js', 'resources/css/jsxgraph.css', 'resources/upstream/LICENSE.LGPL',
    'resources/upstream/LICENSE.MIT', 'LGPL-3.0-or-later OR MIT', 'tools/ci/check-distributed-notices.py'])
    assert.ok(notice.includes(needle), needle + ' is not in NOTICE');
});
