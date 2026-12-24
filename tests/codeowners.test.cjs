// .github/CODEOWNERS covers the files that decide what the exam ZIP and the package ship, and what gates them.
// It only takes effect when branch protection requires Code Owners review (see the comment in the file).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ROOT = path.resolve(__dirname, '..');
const OWNER = '@aacchhee';

const rules = fs.readFileSync(path.join(ROOT, '.github/CODEOWNERS'), 'utf8').split('\n')
  .filter(line => line.trim() && !line.trim().startsWith('#'))
  .map(line => { const [pattern, ...owners] = line.trim().split(/\s+/); return {pattern, owners}; });

// GitHub's pattern rules for the forms this file uses: a leading "/" anchors at the root, a trailing "/" is a folder and everything
// below it, "*" matches within one path segment. The last matching line wins.
function toRegExp(pattern) {
  const anchored = pattern.startsWith('/');
  const folder = pattern.endsWith('/');
  let body = pattern.replace(/^\//, '').replace(/\/$/, '').replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '[^/]*');
  body = (anchored || body.includes('/') ? '' : '(?:.*/)?') + body;
  return new RegExp('^' + body + (folder ? '/.*' : '(?:/.*)?') + '$');
}
function ownerOf(file) {
  let found = null;
  for (const rule of rules) if (toRegExp(rule.pattern).test(file)) found = rule;
  return found && found.owners;
}
function tracked() {
  const out = require('node:child_process').execFileSync('git', ['ls-files'], {cwd: ROOT, encoding: 'utf8'});
  return out.split('\n').filter(Boolean);
}

test('every owner line names the repository owner and a path that exists', () => {
  for (const {pattern, owners} of rules) {
    assert.deepEqual(owners, [OWNER], pattern);
    if (!pattern.includes('*')) assert.ok(fs.existsSync(path.join(ROOT, pattern.replace(/^\//, ''))), pattern + ' exists');
  }
});

test('the files that decide what the exam ZIP and the package ship are owned', () => {
  for (const file of [
    'scripts/build-course.py', 'scripts/install-project.py', 'scripts/release-check.py', 'scripts/test-package.py', 'scripts/p13_assets.py',
    'tools/ci/check-component-pins.py', 'tools/ci/review-dependencies.py', 'tools/ci/assemble-pages.py',
    'tools/p13-webkit-stop.mjs', 'tools/p13-stop-idle.mjs', 'tools/p13-seb-profile.mjs', 'tools/p13-loading.cjs', 'tools/offline-ide-exercises.mjs',
    'docs/exam-site-zip.md', 'docs/exam-seb.md', 'docs/exam-server.md',
    'integration/feedback/jsxgraph-pins.yml', 'integration/feedback/repos.json', 'integration/p13-complete-assets.json', 'integration/offline-ide/_quarto.yml',
    'tests/test_p13_assets.py', 'tests/ci-policy.test.cjs', 'tests/codeowners.test.cjs', 'tests/p13-stop-idle.test.cjs', 'tests/test_release.py',
    'docs/draft/exams/safe-exam-browser.qmd', 'docs/draft/_tools/build.py', 'docs/draft/_tools/tests/test_build.py', 'tests/test_assemble_pages.py',
    '_extensions/ctm-assessment/_extension.yml', '_extensions/choice-exercise/choice-exercise.lua',
    'NOTICE', 'LICENSE', 'package.json', 'package-lock.json', 'CHANGELOG.md',
    '.github/workflows/exam-site-zip.yml', '.github/CODEOWNERS',
  ]) assert.deepEqual(ownerOf(file), [OWNER], file);
});

test('a file added under a covered folder is covered without a new line', () => {
  for (const file of ['scripts/new-script.py', 'tools/ci/new-check.py', 'integration/new/input.json', 'tools/p13-new-check.mjs', 'docs/exam-new-guide.md']) {
    assert.deepEqual(ownerOf(file), [OWNER], file);
  }
  assert.equal(ownerOf('docs/reference.md'), null, 'the other guides are not owned');
});

test('no line is made redundant by a folder line that comes before it', () => {
  // A line is redundant when an earlier line with the same owner already covers everything it matches: the later line adds nothing.
  const tracked_ = tracked();
  rules.forEach((rule, index) => {
    const own = tracked_.filter(file => toRegExp(rule.pattern).test(file));
    if (!own.length) return;
    const earlier = rules.slice(0, index).filter(other => own.every(file => toRegExp(other.pattern).test(file)));
    assert.deepEqual(earlier.map(other => other.pattern), [], rule.pattern + ' is already covered by an earlier line');
  });
});

test('every tracked file of the covered folders has an owner', () => {
  const covered = file => /^(scripts|tools\/ci|integration|_extensions)\//.test(file) || /^tools\/p13-/.test(file) || /^docs\/exam-[^/]*\.md$/.test(file)
    || file === 'tools/offline-ide-exercises.mjs';
  const files = tracked().filter(covered);
  assert.ok(files.length > 30, 'the folders are not empty');
  assert.deepEqual(files.filter(file => !ownerOf(file)), []);
});

test('every workflow is owned, and so is every script or tool that the exam, release, pins and publishing workflows run by path', () => {
  const workflows = fs.readdirSync(path.join(ROOT, '.github/workflows')).filter(name => /\.ya?ml$/.test(name));
  assert.ok(workflows.length > 10);
  for (const name of workflows) assert.deepEqual(ownerOf('.github/workflows/' + name), [OWNER], name);
  const gating = workflows.filter(name => /^(exam-site-zip|release|p13-lock-review|track-components|examples-pages|docs-draft)/.test(name));
  assert.ok(gating.length >= 4);
  for (const name of gating) {
    const text = fs.readFileSync(path.join(ROOT, '.github/workflows', name), 'utf8');
    for (const match of text.matchAll(/\b((?:scripts|tools(?:\/ci)?)\/[A-Za-z0-9_.-]+\.(?:py|mjs|cjs))\b/g)) {
      if (fs.existsSync(path.join(ROOT, match[1]))) assert.deepEqual(ownerOf(match[1]), [OWNER], name + ': ' + match[1]);
    }
  }
});
