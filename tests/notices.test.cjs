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

test('the qs and MIT texts of the Anthropic SDK are kept, named in NOTICE, and the builder and the installed-course test know them', () => {
  const qs = read('integration/assets-licences/anthropic-sdk-qs-BSD-3-Clause.txt');
  assert.ok(qs.includes('BSD 3-Clause License') && qs.includes('Copyright (c) 2014, Nathan LaFreniere and other') && qs.includes('Redistributions in binary form must reproduce'));
  const mit = read('integration/assets-licences/anthropic-sdk-MIT.txt');
  assert.ok(mit.includes('MIT License below still applies') && mit.includes('Copyright 2023 Anthropic, PBC.') && mit.includes('Permission is hereby granted'));
  assert.ok(notice.includes('"Copyright (c) 2014, Nathan LaFreniere and other contributors"') && notice.includes('BSD-3-Clause'));
  assert.ok(read('integration/assets-licences/anthropic-sdk-partial-json-parser-MIT.txt').includes('Copyright (c) 2017 indgov'));
  assert.ok(read('integration/assets-licences/anthropic-sdk-host-environment-MIT.txt').includes('Copyright (c) 2015 James Messinger'));
  assert.ok(notice.includes('"Copyright (c) 2017 indgov"') && notice.includes('ISC') && notice.includes('JS-DevTools/host-environment'));
  const builder = read('scripts/setup-feedback-integration.py');

  assert.ok(builder.includes("'anthropic-sdk-partial-json-parser-MIT.txt'") && builder.includes("'anthropic-sdk-host-environment-MIT.txt'") && builder.includes("'anthropic-sdk-qs-BSD-3-Clause.txt'") && builder.includes("'anthropic-sdk-MIT.txt'"));
  assert.ok(read('scripts/test-package.py').includes('Nathan LaFreniere'));
});
